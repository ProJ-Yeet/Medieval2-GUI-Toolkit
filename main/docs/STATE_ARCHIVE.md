# STATE ARCHIVE - the session log

**This file is history.** One section per session, newest first, saying what
that session did and what it found out. It is not the project's state: that is
`STATE.md`, which holds only where things stand right now and is rewritten
rather than appended to.

Read a section here when you need to know *why* a module does something the
obvious way would not, and the answer is not in `ROADMAP_ARCHIVE.md`. Everything
below was written at the end of the session it describes and was true then.

Split out of `STATE.md` on 2026-09-05, verbatim. Two blocks follow: the session
log, then the decisions that had built up in `STATE.md`'s append-only list.
---

# The session log

## 2026-12-31: what a packed source left behind

Espartan's mod was played by script before it was sent back to him: ten turns as Jerusalem, and two battles with every land unit of
Antioch and Jerusalem, all brought out of Crusades by Unit Transfer. The mangonel stood there black, and the game's log named the sheets
of dozens of sprites. Crusades keeps its files in `packs/`; two places in `transfer.py` looked only in `data/`.

- **Textures baked into an engine's mesh.** The mesh came out of the pack, and was then read at `data/<mesh>`, where it is not, and the
  mesh was skipped without a word. `_engine_mesh_textures` reads it where the source keeps it. An engine whose block the destination
  already has was a "reuse" that looked at the files the block names and never at the textures, loose source or not; it brings the ones
  neither the destination nor the base game has.
- **Sheets of a renamed sprite.** `_rename_colliding_sprites` listed the sheets from the source's folder. With none there the `.spr` took
  its new name and the sheets kept the old one, so one landed on the destination's own sprite's sheet. `_planned_sheets` takes them out of
  the plan, where they are whichever way they were found.
- The same look into the folder made the comparison fail, so a sprite the destination already had was never recognised: each unit that
  shares a crew or a horse got one more copy (`_crus`, `_crus_2` to `_crus_5` in his mod).
- Held against the real Crusades, five units into an empty mod with every sprite's place taken: ten engine textures and thirteen sheets
  missing before, none after, and the other sprites untouched.
- Not the tool's: a faction given a town of 14,000 people of another religion loses it on turn 2 whatever the player does. His Jerusalem
  has 5,000 now.

## 2026-12-30: a capability on the higher tiers, and a set's textures and map models

Two suggestions from Discord.

- **⇅ on a capability** (hyruleanknight, `bldreach.js`). Each tier above gets the row, or the one it has that says the same is taken;
  then they are linked. The link is a `WeakMap` over the working copy's rows and not a field on them: a field would count as an unsaved
  change, and it has no place in the file. Every change to a row goes through `bldCapEdit`, which now compares the linked rows before
  and after, takes the change up, and keeps the printed construction lines in step on each tier it reached.
- **A row not saved yet never changes a line of the file.** It starts as `law_bonus` until something is picked, and with the tick on it
  is on every tier by then. Where a tier has a `law_bonus` of its own the two were linked, and picking `income_bonus` would have
  rewritten that line, or removing the row deleted it. Such a row lets go of the line and gets a copy of its own.
- **Battle settlements** (napoleon6978, `settlefaction.py`). Two folders go by the name of the faction that built the level:
  `blockset/textures/faction_variations/<faction>` and `models_strat/residences/faction_variants/<faction>`. The first is
  not `faction_variants`, as his post has it. The map models are called like the model `descr_cultures.txt` gives the culture for that
  level, so for a faction of another culture they are copied under its culture's names.
- What an earlier set brought is taken away only where one other faction has every file that is left. The first rule, file by file,
  would have taken 43 textures from under DaC's Ireland, whose own models use them: its factions share many.

## 2026-12-30: a town's own garrison

A test of the whole path on Espartan's Big Map: Novgorod brought from Teutonic into a copy, 29 units, none refused, its town, leader,
heir and armies given, the campaign opened in M2EX.

- **Ten regiments in Novgorod were the rebels' own**, and so were two each in Antioch and Jerusalem, added the same day. His map writes
  garrisons as a `garrisoned_army` in the town's block, 3,000 regiments of them, and `campstrat` skipped `unit` lines there. DaC writes
  none, so no test had one.
- The reader takes them as the settlement's `garrison` nodes now, so *Starting armies* in the faction audit counts them and its swap
  changes them. `factionstart` takes the garrison out with whoever else stood in the town: the leader's army is the new one.
  A kind of their own and not `unit`: the guards that count records let a town's buildings and garrison come and go with it, and
  as `unit` a town with a garrison could not be deleted, brought or edited by hand.
- A whole campaign brought from another mod (`campimport`) checks a garrison's units as it does an army's: left out or changed for the
  one asked, and a garrison with nobody left loses its keyword. His campaign planned into DaC has 3,068 such regiments, none of them
  DaC's, and wrote them all before (`test_campimport_garrison`, on a made-up campaign; `test_campimport` needs ROCSS).
- Looked like faults and are not: no win conditions (his file is empty for everybody) and one distant sprite (Teutonic has none of
  Russia's EE Bodyguard either).

## 2026-12-30: a Rome model's own size

`rome.read_model` sized a battle model by its skeleton's scale, and Rome does it by the `scale` line of the model's entry. They are the
same on every entry of Rome and Barbarian Invasion but one: `barb_berserker` is 1.2 on a skeleton at 1.1. A Rome unit brought into
Medieval II is sized to the skeleton that plays it there, as before.

## 2026-12-30: an added faction starts the campaign, and the third weapon's ammunition

Espartan added Jerusalem with Add a Faction, and another editor told him it was in the mod and in no campaign. Ours had said so in a
note, and had every piece: New faction's block (16j-2), a town's change of hands (16h), a leader and an heir (72).

- `factionstart.plan` is the three in one, written by `hordestart.apply` with one Undo. The dialog's *Starts the campaign in* lists the
  towns that may be given: the rebels' all, whose garrison goes, and another faction's when it is neither its capital nor has
  anybody in it. The start is written after the faction's units, so the armies are its own, engines left out; one that cannot be
  written leaves the faction in and says why. Several factions added at once get no town, as before.
- Tried on his Big Map: Jerusalem brought from Crusades with 28 units, and it and Antioch given their own cities, the Turks'.
- **Loaded in M2EX, the mod stopped at `NE Bombard (antioch)`**, a unit the toolkit had brought from Crusades: `stat_ter` names
  `grape_shot`, and only `stat_pri` and `stat_sec` were ever read for projectiles. `Unit.projectiles`, `_effective_projectiles` and
  `rewrite_stat_projectile` read all three now (`test_third_weapon`).

## 2026-12-30: a strat model wears its entry's sheet

"whats wrong with the textures here lol": DaC's dale_general, half black in the viewer.

- His `.cas` still names `late_general_england_strat.tga`, the general he was made from; the game takes the `texture` lines of the
  `descr_model_strat.txt` entry. 102 of the 199 DaC entries compared name another sheet than their entry's. The 3D map had it right.
- `stratscene.skins` gives the viewer a row a sheet, its factions together: the mod's file, else the base game's, else marked as
  not there. A shadow is not dressed; a settlement has no entry and wears what its `.cas` names.
- `v3CasSheet` is the one place the page asks which sheet a mesh wears. The faction picker shows when there are two rows or more,
  with the entry's name where entries share a mesh, and a model opened from an entry's row opens in that entry's sheet.
- Armory Studio still opens a strat `.cas` in the sheet the file names.

## 2026-12-30: a strat model and its skeleton are scaled apart

Makanyane asked on Discord whether we had a way round "short fat generals": a strat `.cas` put on the pack's skeleton as it is.

- **Two scales.** The `.cas` is full size and the game multiplies it by the `scale` of its `descr_model_strat.txt` entry. The packed
  skeleton and its actions already carry `descr_skeleton.txt`'s, 0.7 on every human `strat_` one in vanilla and DaC. A loose
  action has none in it (DaC ships 25, all of `strat_diplomat_fast`). The two scales are mostly the same but not always:
  vanilla's princess is 0.6, its merchant and priest 0.8, its bishop 1.2 and its cardinal 1.6, all on skeletons at 0.7.
- Ours was wrong another way: the vertices were turned about the small skeleton's joints, so the arms stood off the body, and
  the feet sank by a third of a leg. Every strat model that played, in the viewer and standing on the 3D map.
- `v3aGrow` brings the action to the model's size, on the copy played only: its keys stay the file's, so an edit saves what it
  says. `v3aSkinBind` turns the vertices about the model's **own** bones, which the geometry sends as `bind`; five of DaC's
  models have others than their skeleton's.
- `test_stratscale` holds the page to the game's placing, vertex by vertex, in each of those cases. Not compared with the game
  on screen.

## 2026-12-28: the testudo's stats are the mod's, and an action's own keys

- **Siu, Discord: "I'll set a unit with 20 arrow resist and then another with 10".** M2TWEOP has one number for each wall and
  `testudo_settings.lua` held one all along; the window showed it beside the unit picked. It is in a box of its own now
  (`tdWide`), with the number of each wall in use and what a change does to the units standing in it.
- The clone's morale, bonus and fear said "for every testudo in the mod" and Install gave them to the units picked alone;
  `_shared_clones` gives them to the others as well, for Install and Save alike.
- **Original keys** (149s): a file has a pose on every frame, so `akOwnFrames` finds the fewest frames the rest lie in a
  straight line between, but for .35 radians or 10 cm. Tighter than that a fast attack is marked on nearly every frame
  (28 of 33 at .12 radians, 17 now).

## 2026-12-28: the testudo on M2TWEOP can be left, and stands apart until it is formed

Two reports of Leo on Discord, both true of v2.6.0; tried in battles on a copy of DaC, then in `testudo.lua` and `_entry_for`:

- **"Some times disabling the testudo wont disable it at all"**: any order within 0.3 s of the press wipes it, a march, a halt,
  all those given while paused, and the script's own halts after forming. The press is noted and made again (`insist`).
- **"The men are close even when not in testudo"**: the own entry keeps the unit's spacing, only a second entry formed as a
  Spear Wall is written close. After leaving, `opening` passes the unit through a Shield Wall, or it would stay packed.
- That step first made units on the march stand still. Now the script waits until a unit has been quiet: 22 of 24 marches
  given with the press came through, all units left. Units that take no order at all from the start of a test battle were
  seen without the script too, cavalry among them: not the testudo's doing.
- A unit given its testudo by v2.6.0 gets half its loose spacing when it is given one again, and a metre at least: half
  alone put DaC's Citadel Guard (1.2 loose) at 0.6, where its own is 1.0.
- M2EX, the same evening: an engine that closes the ranks only as the testudo forms reads the close distances from
  `testudo_spacing`, right under `formation`. `closes_ranks` looks for that word in the exe, `_entry_for` and `assign` write
  the line only then, and one whose ranks an older testudo closed for good gets his own back. Taking the testudo away takes
  the line too, and a unit copied to a mod not on M2EX leaves it behind (`edu.M2EX_KEYS`).

## 2026-12-28: four suggestions for the building editor

By hyruleanknight on Discord, all in `bldreach.py` and `bldreach.js`:

- **Recruit time in turns**: a box beside every replenish rate (`turnsBox` in `numBox`), 15 for 0.066667.
- **A price after a discount**: a level of the mod that gives one is picked, or the percentages typed, and then what the player is to
  pay and wait. A discount is by material and by class, added up; the cost is rounded down and so are the turns taken off, so the way
  back is the lowest cost and the longest time that come to the figure typed. Percentages 0 to 99 are tried both ways in the tests.
- **Another building beside this one**: to read, with this one's figures where they differ, and *Edit this one* to change places. It
  takes the text pane's column, so one closes the other.
- **Units affected**: which units of the culture a unit bonus goes to, and for the rest the reason. The bonus is the
  settlement's, whichever building trains the unit. The rebels are left out: they share a culture and own nearly every unit.

## 2026-12-28: AGO's shields, and one arm pasted

Report #26 ("Can't detect shield stat in AGO") was the testudo's preview refusing men who carry a shield: "the unit's model has
no shield part". It asked for a part whose type starts with `shield`. AGO is not installed here and DaC's own Khazad Sentries
have such a part, but eleven other models of `Divide_and_Conquer_EUR` failed the same way: Lorien Warders and Sentries
(`handatt1`), Liadan Spearmen (`Oval`), Cardolan Men-at-Arms and Tharbad Tollkeepers (`cloak`), the Watchmen (`kite`), Angmar
Sword Host and Wretches (`orcshield`), and two whose shield is one part with something else, the Mithril Bodyguard's with his
axe and the Armoured Half-Trolls' with the body. Measured over the 371 models of DaC and Big_Map: every such shield hangs wholly on the
left forearm or hand and is at least .29 of the man's height wide, and the widest strap or trimming there is .21. So the line is .25, or
.16 for a part with "shield" in its name (the smallest buckler), and no thicker than .20 (a troll's scythe is .27).

"Just give it a subtle warning but make it so that users can add testudo if they want" (the user, the same day): a model with no
shield at all, ten in DaC, trolls and ents nearly all, is posed as if it held the ordinary one of 277 measured, .46 by .60 of a
man whose head is a metre up. The first wording said the model has none, and the picture of the Mithril Bodyguard under it showed
shields: that is how the merged ones were found, and why the note says none was *found*. Not tried in the game.

The log had only "400" for each refusal, so the report could not say which; `Handler._err` writes the reason now.

skorpio10 on Discord asked to copy one bone's key, "like right arm", to another action. Copy took the whole pose and forgot it
with the action. Now it is kept (`AK_COPY`), also for another skeleton of the same kind of body, and with a handle picked there
is *Paste only: Right arm*; with *Bones* on, the one bone.

## 2026-12-27: v2.6.0 cut

On the user's word ("for now lets publish"), with M2EX's modders told to wait for the engine's own testudo, a
picture guide for M2TWEOP and a call for testudo bugs. What it holds, as `STATE.md` had it:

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

## 2026-12-27: the testudo of its own as a Shield Wall

"can you add ability to choose shield wall when it is its own ability". `eop_shield`, beside `eop_new`.

- In a Shield Wall the game gives the second rank the overhead brace, which in a Spear Wall is the third's: his
  cover goes there (`SHIELD_SLOTS`), for the older `eop_wall` too.
- **The march**: the game takes the step by what the unit's entry could do, a Shield Wall before a Spear Wall. A man
  whose entry can do a Shield Wall marches with his shield before him and the roof opens. So the second entry has
  only the Spear Wall, and the script leaves the unit standing in its Shield Wall: roof closed, still a Shield Wall
  for the arrows. `eop_wall` has one entry and keeps the open roof; its tooltip says so.
- Its way out: the button of such an entry puts it in a Spear Wall, and the script takes it from there to a square.
- Seen on M2TWEOP on a copy of Divide and Conquer: in and out six times, out on the march and in a fight; the AI in
  under arrows, out 30 s after the last and with an enemy near; a battle with both kinds. Losses to one unit of
  archers in 30 s: 8 men with the Shield Walls' number at 8, 34 and 23 at 0, 1 at 63, whatever the Spear Walls' was.

## 2026-12-27: Discord, boiling oil at the gates

"Add kingdoms features into mod: boiling oil and more". `boilingoil.py`, a button in *Walls and towers*.

- **The base game has the spouts**: all 18 of its stone towns and castles (`OilSlot` in the `.world` files), Divide
  and Conquer 28. What a mod lacks is settings: an `oil_level` in the `gatehouse` of `descr_walls.txt`, the projectile
  `oil`, its area effects and two effect sets. Divide and Conquer has all of it but the `oil_level` lines.
- A mod made from the base game has no `gatehouse` block either, and the game stops at a `localised_name` its text
  lacks, which `gatehouse` is there: the new block takes its gate's name.
- The look is the toolkit's own: drops drawn in `drops()`, the steam the game's `smoke4_chimney`. White smoke
  (`smoke0`) glows in the original game at night; oil at colour 255 turns orange there.
- **Who holds the gatehouse decides.** Kingdoms wants the whole unit inside the walls and its banner within 10 m of
  the gatehouse's middle. A unit that walks up behind the gate stops 12 m away: both towers held, no oil. The button
  makes it 20.
- Seen pouring in M2EX on a mod of nothing but the button's files, and in the original game (M2TWEOP) on a copy of
  Divide and Conquer whose own oil was taken out first. A castle was not tried, nor automatic battles.
- For a test, let the unit walk there: placed across the wall line, even for a moment, it counts as outside.
- A custom battle builds walls one level lower than the campaign: a city has wooden ones, a large city stone ones.
- Not done, "and more": greek fire, stone forts and hero abilities come with models or campaigns of their own.

## 2026-12-27: the weapon swap in a battle

Phase 138 was only ever written into a test mod. Two of Divide and Conquer's units on a throwaway copy in M2EX:
swordsmen given the spear hold it right and killed 7 Iron Guards in a melee; spearmen given the bow draw and
shoot in volleys (7 of 82 in 25 seconds at 65 m). No crash. Not tried: a gun, a mounted man, M2TWEOP.

## 2026-12-27: What's new, and pictures out of the downloads

The user: pictures attached to a release stand among its files, "and the users are getting confused what to
download"; and "a newsletter that shows the changelogs with those images when opening new version".

- `web/js/whatsnew.js`, `web/whatsnew/notes.json` (52 releases, 193 KB), made by `dev/release/whatsnew.py` out of
  the release notes. Opens once for each version (`kept`, `whatsNewSeen`), from the version at the top, and from
  Settings > Updates. Somebody who has picked no game yet is not shown it. The notes are in English.
- A release's pictures ship with it and are linked from the repository (`RELEASE.md`, *What's new*). Those of older
  releases are still attached to them and load from GitHub when looked at.

## 2026-12-27: what a mod runs on is found, and has two ticks

The user: "have the tool autodetect if a mod is using eop or m2ex and switch on the toggle also there should be
two checkmarks as a mod can have eop, ex or eop+ex".

- `modflags.found` goes by what lies there. **M2TWEOP**: `M2TWEOP_GUI.exe`, `M2TWEOPLibrary.dll` or an `eopData`
  folder in the mod. **M2EX**: a `data/descr_*_ex.txt` or `.xml` (the original's six archives hold none), a `.bat`
  of the mod or the game folder that starts M2EX with it, or a game folder with an M2EX and no original.
- A tick set by hand stands against that and is the only thing stored; set back to what is found, nothing is.
- With both, M2EX counts: its engine has no limits, so the limit findings stay off.
- The testudo window, a report and a mod made from another go by the same two.
- The card on Home is tidier with it (the user: "a bit congested and a bit of an eyesore"): both ticks on one line,
  the screens in three even columns with symbols of one size, and the jobs of now and then (a new mod from it, keep its
  units, widen settlements, testudo, the two M2EX conversions) folded under *Tools* (`homeToolsHtml`).
- And the mod's logo at the top right (`modlogo.py`): its own `.ico`, else its loading screen's logo, else its splash;
  the game and the four Kingdoms campaigns wear the helmets that are icons in the game's program (the user asked for
  those), read there and never shipped. `test_modlogo`.
- On the installed mods: Divide and Conquer in Steam is M2TWEOP, its copy beside M2EX both, Big_Map and the four
  Kingdoms campaigns there M2EX. Suite: `test_modflags`.

## 2026-12-27: Discord, three for the building editor

All three from hyruleanknight, in the building editor, English and the seven started languages.

*The line's name.* The game takes one key for a whole line, `{<line>_name}`, with no culture forms; it is a
box at the top of the editor now. Ten lines in Divide and Conquer and three in Big_Map have none: the
editor says so, and so does the tree check (`tree.no_title`).

*A tier added or removed* (`plan_add_level`, `plan_remove_level`; `test_building_tiers.py`). A copy brings
the level's block as written, its texts for each culture and faction (`{grand_lodge_turks}` is one) and its
pictures, all in one Undo. What had to stay in step: the `levels` line, the upgrades of the tier before, and
the numbers another line's `convert_to` gives, which count this line's tiers from 0 (Big_Map's castles into
its cities). A tier put in the middle shifts what older saves point at, and the preview says so. Removing is
refused while a line about buildings names the tier; a level can be called `castle` or `market`, so a bare
word elsewhere does not count. The search behind this and *Delete building* asks for the plain word first:
the pattern alone took 4 s on Divide and Conquer.

*Dummy capabilities.* The report was right, and it is the mod's doing: the original game prints no line for any
`construction_*_bonus_*`. It prints `taxable_income_bonus` (1% a point) and `population_loyalty_bonus` (5% a
point) and does nothing with them, and Divide and Conquer reworded those two in `text/strat.txt`. So the
editor marks which are display only and which are not shown, and keeps the two in step with the bonuses:
by itself where the mod already pairs them (`shown_caps`, `used`), by a tick elsewhere, with what the mod's
text says now, since in a mod that never reworded them the line would read "Tax income bonus". M2EX prints
the bonuses by themselves and raises tax by `taxable_income_bonus`, so a mod marked for it gets none of
this. Not seen in the game: the reporter sees DaC's lines there, and nothing else was tried.

## 2026-12-27: Discord, the picture in the construction folder; the keyframe editor in beta

hyruleanknight: *Copy art to other cultures* wrote a level's small and constructed pictures and not the
one in `ui/<culture>/buildings/construction`. The toolkit did not know that file. The game reads the
picture of a building that can still be built from there only, and shows a plain stand-in without it, the
small one there or not. In Divide and Conquer 1,938 of 2,228 are the small picture byte for byte; the
game's own are 64x51 where the small ones are 78x62. Now `icon_stem` has a third kind, `construction`, and
all three that write building pictures write it: the copy (the source's own one, or its small picture
where it has none; `_construction_twin`), a small picture replaced from the picture dialog, and the plain
cards drawn for a new building. No new tick: the small picture is both files. `test_building_art.py`.

The keyframe editor and *Swap animations* are drawn only with *Opt into beta features* ticked, by the
user "for now". *Swap* had taken the kit panel's place in the Animations tab, and that panel is released:
it is back there without the beta. Its fixes (149m) are for everyone (`test_beta_gates.py`).

Linking and hiding by keys (149p, in `ROADMAP.md`), asked for by the user the same day, are a layer laid on
the pose last: rows of `clip.keys` beside the parts, so Undo, drafts, projects, dragging and a new length
took them with no code of their own. The links are put on in the order of what hangs on what
(`akLinkOrder`). The curves (149q) are the same day's: a key's `e` is a name or four numbers. The battle it was tried in showed that the game turns the places a weapon's action keys
(*Where the game puts a weapon*, in `ROADMAP.md`); the viewer and the editor know that now.

## 2026-12-27: what crashes the game, tried in battles

Asked for by the user: the rest of the list of slots a skeleton cannot do without, one at a time and then
one more each time. The write-up is in `ROADMAP.md` under *What crashes the game (149m and n)*, with the
crash addresses that tell a missing animation from a user's report. New: `skeltables.py`, what a packed
skeleton stores behind its slots made anew by the kitbasher, the single swap and the Rome conversion, and
`animkit.mend_kits`, called when a mod's modeldb is read. Not touched: `testudo.py`, which changes no slot
the tables speak of, and `weaponrest.py`, whose skeletons are a weapon's and only follow the man's.

The full pass: 412 suites, six red. `test_campfiles`, `test_namekeys`, `test_renames` and `test_luaapi` are
the ones of 2026-12-26 that want a compiled `.strings.bin`; `test_akbake` took a stray `out.py` in the temp
folder for its own, and `test_animkit` asked for the old reason: both mended.

## 2026-12-26: Discord, every unit in the pickers, battle settlements and PBR maps

KuroGuroChan: units with `no_custom` do not show when a new unit is made from one of the mod's
in Armory Studio. Nothing filtered by the attribute. The shared picker drew 400 units and dropped
the rest without a word, and what a mod adds last was what went: 140 of Divide and Conquer's 176.
The other lists of units had the same cut, at 120 to 400 (New unit, a building's Add units, compare,
a soldier or upgrades from another unit, a transfer's base unit); none of them stops now. 955 cards
repaint in 75 ms (`test_unit_pickers_ui.js`).

napoleon6978: a faction newly given the eastern European culture fights in northern European towns.
So does every other: the game has no eastern European ones and gives that culture the northern set.
What tells factions apart is a `.worldpkgdesc` per settlement, naming a faction and a model, and
several may name one model, as Divide and Conquer's do. **Battle settlements** on the Factions screen
writes those (`settlefaction.py`): any set the mod or the game has, for any faction.

- A faction with none of its own takes the first of its culture's files, whoever it was made for. So
  ours go in a folder that sorts last, and every other faction is compared before and after: one that
  would change is given files that keep what it has.
- Not forts: the game asks for those by a variant too, which its own do not name, so one faction's
  would be handed to all. Nor the buildings inside the walls, which go by the culture.
- Seen in M2EX: England besieged in its northern town, then with the Middle Eastern set in a Middle
  Eastern one, its hall and church still northern. Not seen on M2TWEOP or the original game.

skorpio10: PBR textures for M2EX. A tick in the bake step writes the `_pbr` file M2EX reads beside a
sheet (`armpbr.py`): from the source's own mask, a glTF's material or the maps beside an image, and
from the part's material where there are none.

- No model file names a `_pbr`, so the cleanup listed those of every M2EX mod as files nothing uses.
  They count with their texture now, and go with it into an install, a transfer, a unit pack and a
  sorted folder (`modeldb.pbr_beside`).
- Seen in M2EX: a knight baked and installed so, both files named in the game's log, his mail
  reflecting. All of him marked metal, painted cloth and all, came out dark bronze: the note says so.
- Nobody had a PBR mod to try here. The names and channels are M2EX's; a real set is still to be tried.

skorpio10's animation editor with keys, filling in and bones to pull is Phase 149, in already. All
three suggestions are answered on Discord and tagged as implemented; the three open reports (#23,
#24, #25) were answered before and wait for the release.

The full pass: 411 suites, ten red with the one of ours mended. Nine fail at the same checks on the
commit before (`a9340688`, compared in a copy): `test_campfiles`, `test_namekeys`, `test_renames` and
`test_luaapi` want a compiled `.strings.bin` the installed Divide and Conquer no longer has,
`test_models_only`, `test_mount_base_import`, `test_replace_unit` and `test_stratchar` meet the small
test mods in Steam's `mods/`, `test_akbake` refuses one bad name less than it should. The first four
should make the file they read, `test_akbake` is not looked into. `test_meshwrite` ran past its 900 s.

## 2026-12-27: the testudo window asks less, and M2EX takes it by hand

The user: detect whether the mod runs on M2TWEOP or M2EX and say so; two choices on the one, side shields on
the other; assignable in the unit file by hand; units that have one stay changeable; how it is done, with the code.

- `testudo.overview` gives `game` (`ex`, `eop`, `plain`), shown with a drop-down to correct it.
- **M2TWEOP**: an ability of its own, Yes or No, and with No, Spear Wall or Shield Wall. The three go together in
  one army (seen in a battle: all three formed side by side, and the AI's own units too). Shared are the numbers
  against arrows, one for every Spear Wall and one for every Shield Wall of the mod.
- **M2EX** whose engine knows them (`reads_words`): the attributes `testudo2` or `testudo3`, and `testudoside` for
  side shields, are all a unit needs; `testudo.assign` writes only those. Typed in by hand for five units with
  ordinary spacing, all formed, marched and fought (seen in M2EX). The button for side shields works only on the
  units that have the word. The plain `testudo` of before still means two ranks with side shields.
- On M2TWEOP a word cannot make one, as the unit needs animations of its own: `testudo2` and `testudo3` only mark
  the unit, and the window opens with it chosen.
- A unit that has one can be given another in its place (`_as_new`): made from its own models again.
- **How it is done, with the code**, folded at the bottom: `testudo.explained`. For M2TWEOP it reads the plan, so
  the lines are those Install writes; `test_testudo` holds the two together.
- The script on M2TWEOP: a unit led by the general or a hero has his ability on the button, so nothing got it out
  of the formation a battle loads it in. It is told by `changeFormation` now (seen; `test_testudo_ai`).
- Suite: `test_testudo_words` (no game needed). Not seen: Spear Wall's in plain Medieval II with this version.

## 2026-12-27: the testudo window made simple

The user: "i want the process to be as simple as possible so any one can add it into any mod".
The window opens on the units, each with its card and two buttons, **2 ranks** and **3 ranks**;
beside them the unit in formation, what is chosen, **Install** and **Undo**. How it is had
(Spear Wall, M2TWEOP, M2EX) is taken from what the mod runs on; that choice, the numbers, the
AI's use of it and the skeleton are folded under **Advanced**.

- Units of two ranks and of three go in one job (`ranks` and `names` by unit in
  `testudo.options_of`, `shape_of`), so one Undo takes all of it back.
- The name on the button is typed beside each chosen unit, "Testudo" when left empty. M2EX has
  one name for the whole mod; left empty it stays as it is (`name_ex`).
- **Undo** is the newest testudo job of the mod in the log (`last_job`). It is off, and says
  why, when a file of it is newer than the job: that change would be lost.
- New among the numbers, M2TWEOP: whom the men frighten while formed, on the second entry like
  morale (not seen in a battle yet). A mod's first testudo starts at 8 against arrows, not the
  game's 4.
- The script on M2TWEOP: with some of the selected units formed and some not, one press forms
  the rest (seen in a battle). M2EX, an engine outside this repo: the side shields start off, and
  their button is there only while the unit is formed.
- `unitpick.js` has wide rows for it: the card, the name, and the caller's own markup at the end.
- A mod with no animation packs of its own is told so: there is nothing to add the moves to.

## 2026-12-26: the testudo's settings in its window

The numbers every testudo of a mod shares can be changed in the window, and **Save settings**
writes them for the units that have one already, with no unit picked (`testudo.settings`, one
job in the Log, one Undo). Before this a number could only be set along with another unit, and
giving one rewrote the `<testudo>` part of `battle_config.xml` whole, so a charge number put in
by hand was lost; it is kept now.

- **M2TWEOP**: whether the AI uses it and how long it holds on after the last arrow, one unit
  shooting or three, go in `testudo_settings.lua`; the script with that rule came in with them
  (seen in battles, a siege and a campaign battle on DaC the same day). Morale and a bonus
  against cavalry go on the second entry, so they come and go with the formation. Armour,
  defence skill and shield cannot: every man copies those as the battle loads. A unit whose
  shield wall is its testudo is left alone by the AI, which would not get it out again.
- **M2EX**: how many of a hundred a charge still kills, and points of defence in melee, in
  `battle_config.xml`. An engine is offered only what its exe names.
- Suites: `test_testudo_settings` (no game needed) and `test_testudo_ai` (the script in a
  make-believe battle). The extra morale and cavalry numbers are not seen in a battle yet.

## 2026-12-26: a blank 3D view says why

The user: two people saw no models in the toolkit where the user's own PC drew them, in
Firefox, and both have AMD cards. "Add it", to: say why 3D failed, and on which card.

**What was silent.** A browser that gives no 3D was told of only in Armory Studio and the card
maker, with no reason. A card that will not *link* a program was told of nowhere: Armory Studio
did not ask, and drew nothing. A shader that did not compile stopped the page once, and every
draw after it was blank.

**What there is now.** `gl3d.js` is the one place that asks for a context (`glContext`) and
builds a program (`glShader`, `glLink`); `tests/test_gl3d.js` holds every other file to that. A
refusal is shown where the model would be: the browser's or the card's own reason, the cards and
drivers Windows lists (`report.graphics_cards`, read from the registry), and *Report it*. A
report with its logs has a `graphics.json`: those cards, the browser, the card it says it draws
with, and the reasons. A bake light the card refuses leaves the model on screen without it.

**Checked** in Edge on Divide and Conquer: 3D switched off, a program refused (by a changed
answer in the page) and a normal card, in the viewer, the gallery, Armory Studio, the testudo
preview and the 3D map. **Not seen:** Firefox, which is not on this PC, and an AMD card. So why
those two saw nothing is still not known; their next report will say it.

**The full pass**, on the branch: 404 suites, 1,807 s with a game and another session running
beside it, 29 skipped by name, 44 with skipped parts, 8 failed, none by this change:

* `test_models_only`, `test_mount_base_import`, `test_replace_unit`, `test_stratchar`,
  `test_romeback` and `test_card_coverage_ui` failed the same way on the commit before it.
  `test_romeback` says M2EX was running and held the packs, `test_stratchar` names
  `eop_swap_test` and `sigil_test`, two small test mods in Steam's `mods/`, and the card one
  needs `main/.tmp/`. The other three were not traced; the test mods are the likely cause.
* `test_startup` and `test_meshwrite` (over its 900 s) passed alone, the first three times of three.

So before a release: the game closed, the test mods out of `mods/`, and the pass once more on
`master`. It has not been clean since the groundwork, Rome and the animation work came together.

## 2026-12-25 to 26: every window size, the plan for an exe, and its groundwork

The user: "start making our tool a proper exe file rather than html", then "go with the free
routes and write the plan", "making the ui more responsive like for the different resolutions",
and of what was offered next, the groundwork and the animation editor's crash.

* **The plan** (3aa4e1e0, c590ef0b): `EXE_PLAN.md`, with a trial window that ran v2.5.6.
* **Window sizes** (ccb854c5, cca5e480): the page, then all that opens over it, from half a
  screen and a small laptop to 4K. Found by opening every screen and dialog at five sizes.
* **The crash** (a81eeaaf): Set, Trim and Speed on a loose animation sent back a pose without
  the weapon skeletons' bones, and the 3D view stopped on it.
* **Phase 144** (d264980a, c963dc9c, 1261eabf): what each piece does is in `EXE_PLAN.md`.

**Checked.** A copy of v2.5.6 updated itself to a trial build through its own updater, and that
ran in window mode on its trimmed Python; the zip was 33.2 MB against 37.9. Two browsers at once
shared the kept data. Skins from the new DXT5 encoder were seen in M2EX, **sprites were not**.

**Worth knowing.** A bare `addEventListener` at the top of a page script breaks four suites that
run the page under node; it is `window.addEventListener` (it happened twice in two days).

## 2026-12-26: Rome 4 to Rome 8, and the Rome phases closed

The user's order, "do these steps in order, then stop", then "do all in parallel if you
can": Rome 4 (67a2a197), Rome 5 and 6 (c56bdde6), Rome 7 (158aa4fb), Rome 8 (f39771ac),
the port both ways in the composer with every language (53009290), the cache cleared after
a week (e0856d85). Write-ups in `ROADMAP_ARCHIVE.md`, what stays open under *The Rome
phases* in `ROADMAP.md`. Uncut.

**Checked.** The full pass before the merge: 400 suites, 743 s, 31 skipped by name, 47 with
skipped parts, 2 failed and neither of them Rome's:

* `test_card_coverage_ui.js` reads `main/.tmp/cards_strings.json`, which is not in git, so
  it fails in every fresh checkout and passes in the maintainer's own.
* `test_kept` failed once under the load of the pass and passed 4 times of 4 alone.

After the last change only the suites it touches were run again: `test_romeport` 62,
`test_romeback` 74, `test_animcross` 41, `test_docs` 7, all passed.

**Found by looking in the games, not by a suite**: riders in the air on an elephant with no
skin for their faction (`romeport.dress`); a javelin and a shield held the other way; holes in
the shoulders without `model_flexi_m`; and *his own animations* not on offer, with no
word why, for a Rome mod with no packs (it says so now, and the Animations tab gives them).

**How it was run**: on a copy of Rome (3.7 GB) and a throwaway mod in M2EX, one game at a
time, both deleted afterwards. The Steam folders were only read. The switches that start a
Rome battle or campaign are under Rome 4 in `ROADMAP_ARCHIVE.md`. The pictures for the next
release post are with the others that wait for it.

## 2026-12-25: the Rome phases scoped, Rome 1 to Rome 3

The user asked for the toolkit to work on Rome: Total War and for units to be ported
between the games, in phases called the Rome phases. Scoped as Rome 1 to Rome 8 in
`ROADMAP.md` from measurements of the installed game; the order (a Rome unit into Medieval
II before the other way) is the user's choice. Rome 1, 2 and 3 built the same day,
write-ups in `ROADMAP_ARCHIVE.md`.

## 2026-12-25: the five things left to see in M2EX

One small mod built with the toolkit's own writers, muted, on the user's word. All five
work; two findings, on Dismount and on the testudo.

- **Dismount** (143d): the button puts the knights on foot as the unit `dismount_as`
  names: its attack 13 for their 10, on its skeleton. **They still hold their lances**:
  the line changes how they fight, not the model. In `ROADMAP.md`, open.
- **The testudo in place of Spear Wall** (142, `vanilla`): wall and roof, but the roof
  is whole only with guard mode on; off, only the last row lifts its shields. The note
  in the window said every man does; put right in every language.
- **A joined action** (after 143): idle, then the strike, then idle, with no jump. Feet
  as in the game's own two actions, also where they dip into a slope. Undone after.
- **A widened town and castle** (141, 1.6): walls closed, gates on their roads, men
  walk in through the streets.
- **Light Bake** (118): the feudal knights beside themselves baked, default settings:
  9% darker on average, rivets and mail raised. On a PBR chest plate the difference
  *Flip normal map green* makes is too small to say which way round it should be.

How: `--debug.bypass_to_custom=<battle>`; a script in `script/modules` moves the battle
on by `::battle.current().phase`, puts units before the camera (`placeAt`, with
`cameraRestrict` off) and presses Dismount (`::ui.hud.useAbility`). Traps: a battle on a
sea tile stops the game in its opening camera; a unit of another faction's has no skin
and is not drawn.

## 2026-12-25: a damaged battle_models.modeldb, from a report to a window (report #25)

`ago_beta` lost a model to a hand edit and kept the count at the top of the file. The read
died at the very end, on nothing, and the message blamed the length of a name.

**The count is put right as the file is read** (`modeldb.mend_count`): backed up, in the
Log, and told to the page with the heartbeat's reply. Only the count, which is certain; the
other mends stay an offer. An undone one is not made again.

**An error is translated whole.** A message inside a message was left in English; `annotate`
marks both now. The reader's 22 sentences have IDs, made into text only when asked for,
since a view of a broken file tries thousands of places and every message is remembered.

**Show me the place.** A refused read that knows where it stopped sends `spot`; the bar says
the error and opens the part of the file around it (`modelspot.py`, `modelspot.js`), the
likely cause and the stop marked. An edit is checked against the whole file, then saved by
Raw text's writer. Writing its test showed that a texture list's count one too high was
blamed on the next list's count; the entry is now read once more with the lower count, and
if that reads the count is what gets named. Only the modeldb's reader says where it stopped
(`at` on the error); another file's reader gets the button by saying so too.

Tried in the page on a damaged copy of Divide and Conquer's 16 MB file, in English and
Chinese; the reporter's own file was never seen. 382 suites, none failing once two text IDs
were written out whole. Answered, all with "in the next version": report #25, and on Discord
napoleon6978 (packed files) and skorpio10 (unit filters, bulk changes). The answer to #25
names the count only, not *Show me the place*. A draft for sugarymedusa84 (starting armies,
rosters apart) is with the user and was not posted from here.

## 2026-12-25: the audit, the Discord suggestions, and files that fetch themselves

The audit's report is `AUDIT_2026-12-25.md`: what was found, changed, measured and left.
After it, two wishes of the user's and one from Discord (sugarymedusa84):

**Starting armies of a faction's own units.** Add a Faction never writes armies; the
reporter's `descr_strat.txt` listed Russia's units under Novgorod, 18 regiments of 18. The
faction audit counts them (`Starting armies`, a note) and `ownarmies.py` names the
faction's own unit for each: the one of the same name with the slot in brackets, else the
nearest in class, category and cost. One save, one Undo. A unit's name in `descr_strat.txt`
ends at a tab, so names with spaces and brackets hold. Not tried in the game.

**Nobody is asked to unpack.** `gamepack.file_for` finds a file in the mod, its archives,
the game's `data/` and the game's archives. `Mod.game_or` had kept ordinary mods out since
98f, with no reason written down; opened to every mod inside a game folder, all suites hold.
A save starts from the file that was read, so the mod gets a whole copy: adding a climate
to a mod without the file had written one climate, which hid the game's twelve.

**What that turned up.** Copying Russia in the reporter's mod gave 0 pictures, because
only loose art was looked for; the game's archives have 106 (`factionclone.game_art`; of
the unit cards only those of units the mod has). Renaming looked for the slot as a whole
word, where `_` counts as a letter, so `faction_banner_sicily` and `symbol24_sicily_roll`
stayed behind: 5 of 27 in Divide and Conquer. It uses the clone's rule now, and
`descr_banners_new.xml`, which finds its pictures by path, follows. Doing the rename on a
copy and running the faction audit on the result showed the next one: M2EX's text models
(`descr_model_battle.txt`) were not renamed, so the faction's men had no skins. The
picker's pictures beside a campaign's files (`leader_pic_<slot>`, `map_<slot>`) come along
in a copy and a rename as well.

The first full run failed four suites, all for one reason: a folder outside any game was
given the faction list of the install in Settings. `file_for` now stays with the game the
mod sits in, as `lookup_own` has since 2026-12-21.

**A trap for tests.** `config.save_settings` in a worktree is kept: a demo copy named
there as the game made three suites fail on a mod with half its files.

## 2026-12-25: the add-ons in M2EX, then four pieces from Mylae's editor

**In M2EX** (small test mods, muted, stopped by the user part way): the governor
and leader conditions of 143a hold; the five add-ons of 140 all run, with faults
in four of them fixed (4891f822). A saved custom battle starts straight away with
`--debug.bypass_to_custom=<name>`, and scripts in `script/modules/*.nut` stand in
for the mouse. Not reached: dismount order, 142's testudo, a widened town and
castle, the bake looks.

**From Mylae's editor**, on the user's word, what makes our own screens better
rather than new ones: write-up in `ROADMAP_ARCHIVE.md`, at the end of Phase 143.
Trap for next time: `campmap`'s index gives a settlement to declared provinces
only, so `mapcheck._undeclared` looks up its own.

## What STATE.md held until 2026-12-25, moved word for word

It had grown to 2,665 lines. The entries below are as they stood, newest first:
the sessions and cuts, then its phase table, method notes, upstream log and
decisions. Its *Read first* list is `MODULE_NOTES.md` now.

**Built 2026-12-24, uncut: the leftovers that need no game** (the user: "finish up anything that doesnt require you to check in game"). The saves of 143, 139, 138, 135 and the Armory's own texture names, each through the running toolkit on a full copy of Big_Map: applied, read back, undone, compared byte for byte. All write what they should. Found and fixed there: (1) **an undo never brought the compiled text back**: the game reads `text/*.txt.strings.bin`, so an undone name went on showing (`transfer._recompile_text`; a mod with the compiled text alone gets its own file back, `cleaner.keep_compiled`); (2) **a new unit from Armory's Install to mod, the weapon swap or a Lua script had no name in the compiled text** (`cleaner.refresh_for`, also after marks); (3) the fort form no longer asks an M2EX mod for a type beside the culture. The Mounts tab's missing-skin warning covers mounts of one model, and saving a mixed unit has one of its own. `test_cleaner` 23, `test_armory_install`, `test_m2ex_lines` 38. The tester's Armory doc has no open bug. Full suite: 59 of 330 fail, 73 the run before; of the 12 new ones 8 were a refused local port and pass alone, 4 fail the same on `ac6bd080` (Big_Map and teutonic are no longer in the Steam folder).

**Built 2026-12-24, uncut: Phase 143, Mylae's December work, most of it M2EX's formats** (the user: "finish it all then"; write-up in `ROADMAP_ARCHIVE.md`). 143a: M2EX's fort line, governor and leader conditions, price multipliers. 143b: `map_heights_ex.png` kept exact by every save that writes heights (`heightsex.py`). 143c: Models editor > *Mounts*, `descr_mount.txt` with its seats on the model (`mountedit.py`, `mounttab.js`). 143d: units of several models and M2EX's own unit lines (`mixedunit.js`). 143e: radar pictures from the map (`radar.py`). 143f: a land bridge check, land below the sea kept dry. `test_m2ex_lines` 38, `test_heightsex` 23, `test_mountedit` 37, `test_m2ex_units` 33, `test_radar` 14. All seven languages whole, proofread by hand, not by Gemini. **Seen in M2EX, 2026-12-24, on a small made-up mod:** the fort under its name, still there empty after a turn; unit and building prices by their multipliers; a painted peak through `map_heights_ex.png`; the drawn radar picture; a horse pool and a Town Militia of several models in one battle; the game's log counts the unit marked `can_dismount`. A pool horse with no skin for the unit's faction is drawn as nothing, its rider in the air: the Mounts tab names it, with the factions (`edit.models_without_skin`), an ordinary mount of one model too, and so does saving a mixed unit. On Divide and Conquer six horses have none for `united`. **To try in M2EX:** the governor and leader conditions, a dismount order. Every save tried on a full copy of Big_Map, see the entry above. Full suite: 73 of 330 fail; against the run of the same afternoon six were new: three real slips, fixed (picked entries and mounts could not be planned in Transfer, a width rule from 142, the rule count), two a refused socket or load and passing alone, and `test_luaapi`, past the 900 s limit under load, 131/131 alone.

**Built 2026-12-24, uncut: Phase 142, a testudo for any shield unit** (the user asked; write-up in `ROADMAP_ARCHIVE.md`). Home > *Give units a testudo...* (beta): `testudo.py`, `testudomotion.py`, `testudo.js`. The motion is made from the unit's own animations, so nothing of another game or a mod ships. Four ways to have it, each saying what it needs (plain Medieval II, M2TWEOP twice, an M2EX build with a testudo), two tiers or three, man or dwarf, side shields on that M2EX, arrow defence where it can be set, a preview in formation, several units in one job. `test_testudo` 100, `test_animkit` 76. Strings by Codex in all seven languages. **To try in the game: one unit on each of the four ways, in a custom battle.** The full suite of Phase 143 (above) ran with it in; the one slip it found from 142, a width rule, is fixed.

**Built 2026-12-23, uncut: Phase 141, wider battle settlements, and what was left of 118 and 119** (write-up in `ROADMAP_ARCHIVE.md`). Home > *Widen battle settlements...* (beta): `settlestretch.py`, `stretchjob.py`, the source's engine in `vendor/settlement_stretch`, one job and one Undo. The user chose to port the author's code, knowing where its format knowledge came from. `test_settlestretch` 28. **To try in the game: one widened town and one castle, in a custom battle.** 118: an object on two sheets is baked onto one joined sheet (`armlit._join`, `test_armlit` 59). 119: Stop says so plainly; the vendored Keyforce add-on is v1.27.0 (Shadows now 0.5 by default). **The full suite owed for 138 to 140 was run at `e423e7f0`:** 59 of 323 fail; 56 fail the same way on `09105b4c`, the other three were a refused local port and pass solo. No scheduled phase is left but the parked translations; what else is open needs the game run by the user (101m, 118, 128e, 140, 141).

**Built 2026-12-23, uncut: Phase 140, five M2EX add-ons, none run in the game** (M2EX is not installed here; write-up in `ROADMAP_ARCHIVE.md`). Scripts > *Add-ons*: Army Sort, Upcoming Events, Recruitment Filter, Recruiting for Forts, Unit Upgrades. Tested against a stand-in for the game (`tests/_nut.js`), names checked against M2EX's script reference. The map tint was not built: M2EX does it itself since 2026-12-06. Fixed with it: a tick taken out of an add-on was written as true. `test_phase140` 40, `test_addons_nut.js`. Strings proofread by hand. **To try in M2EX: all five.** **The full suite was not finished for 138 to 140** (stopped on the user's word after 9 minutes, no report): only the suites named here and their neighbours ran. Run since: see 141 above.

**Built 2026-12-23, uncut: Phase 139, map helpers** (write-up in `ROADMAP_ARCHIVE.md`). Campaign Map > Paint > *Helpers* (`maphelpers.py`): land a town cannot reach, found and given to the neighbour who can; the coast in view smoothed. The new region's step 2: *Carve it out for me*. Mercenaries: *Split by province*. Settlement: *Typical for its size*, by the campaign's own towns. The map ones are strokes of the paint session. `test_phase139` 43. Strings proofread by hand, not by Gemini. Saves tried on a copy of Big_Map (2026-12-24). Not tried: the game.

**Built 2026-12-23, uncut: Phase 138, weapon swap** (the user: "start a new session that continues till 141"; write-up in `ROADMAP_ARCHIVE.md`). Armory Studio > *Weapon swap* (`weaponswap.py`, `armswap.js`): a weapon from one unit's model into another's hands, its art packed into free sheet space for every faction and LOD, on the weapon's own skeleton and bone table; a look in seconds, then a new unit, the unit itself or the entry alone, one Undo. `test_weaponswap` 42. The new strings were proofread by hand: Gemini's quota is out until about 2026-12-30. Write tried on a copy of Big_Map (2026-12-24). Not tried: the game.

**Built 2026-12-23, uncut: Phases 136 and 137.** 136: the unit library, Home > *Keep its units* (`unitlib.py`): a mod's units kept without the mod, art as hard links, a read-only source for Transfer. Tried on SSHIM (6 GB for 0.04 GB of disk) and the copy deleted again. 137: *Stats from tags* in Unit Sheets (`sheet_tags.py`): tables worked out from the mod's own tagged units, reasons, outliers, prices, staged as sheet drafts. `test_unitlib` 26, `test_sheet_tags` 30. Not tried: the game.

**Built 2026-12-23, uncut: Phases 132 to 135, from M2EX Total Mod** (the user: "ok do till 135", then "work till 137"; write-ups in `ROADMAP_ARCHIVE.md`). 132: two bugs (`gamepack.extract` under many requests, M2EX's `soldiers { }` units read with all their models), five Health rules, weapon sounds checked and carried by Transfer (`weaponsounds.py`), a modeldb with a broken entry opens to look at. 133: *All levels* / *All officers* in the Unit Editor's 3D column (`v3line.js`). 134: *Same look* (`lookalike.py`). 135: marks on units, applied as one job (`marks.py`), with a skeleton check on the soldier line. `test_edu_soldiers` 29, `test_phase132` 29, `test_phase134_135` 31, `test_v3line_ui.js` 9. Apply and a mixed unit tried on a copy of Big_Map (2026-12-24). Not tried: the game.

**Built 2026-12-23, uncut: reports #23 and #24, a faction brought into a mod on M2EX's text models.** One model that already named the new faction stopped `clone_text_models` for the whole file, and `_lay_skins` wrote the `.modeldb` the game does not read, so campaign armies and captains stayed invisible: skins are now added model by model, in the file the mod reads. The symbol model's own texture comes with it (a black city banner), and so does the source's symbol sheet in `descr_standards.txt`, with the `standard_index` that picks it (Russia's symbol on army banners); a roster that counts past its own sheets keeps the frame's, with a warning. `test_factionbring` 46, `test_modeltext` 24. **Checked 2026-12-24 on the reporter's own Big_Map** (installed here, Novgorod in it as v2.5.6 left it): its three starting armies are Russia's units, and none of their models, horses, captain or general had a `novgorod` texture row. On a copy with Novgorod taken out, one model still naming it, v2.5.6 skins none of them and master all; 29 of 29 units brought, every texture found, `standard_index` 26. Shields not re-tested there (the copy kept v2.5.6's). **Seen in M2EX the same day** (Dec 23 build): the campaign army, its horses and general, a custom battle's captain and the city banner all show. **Found there and fixed the same day:** (1) army banners showed the rebels' mark: the engine keeps one symbol slot per faction and an index past them runs on into the rebels' sheets, so `_lay_standard` now stays under the faction count: the symbol goes first on a sheet of its own, or in a cell no faction uses on a copy of the mod's sheet when it has cells to spare. (2) 23 of Russia's units stayed in Novgorod's custom battle list: the new faction leaves the `era` lines of units it does not own (`_leave_eras`). (3) 132 recruit lines offered it units it does not own: it leaves those too (`_leave_pools`), and since the brought units' lines are copied from them, Unit Transfer now copies the ones that name the frame (`TransferOptions.recruit_as`). `test_factionbring` 57. On his mod again: index 24 of 26, no stray era or recruit line, all 132 lines of the brought units kept. **Seen in M2EX 2026-12-24** (a build of 15:23 that day): the bear on the army banners at Novgorod and Luga, 14 units in its early custom battle list, each once and in its own colours, its own spearmen and archers recruitable, no ownership error naming it (132 before), three turns ended and a save loaded, and its shield in the end-turn strip and on the faction summary button (the icon pages there are v2.5.6's). Nothing left open; both issues are answered and stay open until a release has it. Not a fault in his mod, only in the stripped copy, whose old sprites were left in: 61 of 66 sprites renamed `_teut` lack their picture (his: 5 of 5 have it); worth a look for a faction brought twice.

**Built 2026-12-23, uncut: three Discord suggestions from skorpio10.** All three answered and tagged Implemented; the replies promise the next version. Armory's detail view has *Set pivot*: the object turns and scales about the middle of what is selected (`o.pivot`, before the object's own move; `armPivotSet`, `armory.own_pivot` in the bake and in the flagbearer's way back), and vertices or edges along one line also give it a hinge (`o.hinge`) that R turns about, in the detail view too. The model viewer's *Edit this action* has a *Bones* button (`v3AnimBonesDraw`), the bone picked in the editor in blue. The install screen names the main and the attachment textures and their normals, and gives each a folder (`armunit.sheet_names`, `_sheet_dirs`; `NewModel.texture_dir`, `attach_dir`, `rename`); blank keeps the bake's names; two sheets that would land on one file are refused. `test_armory_sheets_pivot` 9, `test_armory_pivot_ui.js`; tried in the app on DaC's anfalas_bodyguard. A real install tried on a copy of Big_Map (2026-12-24). Not tried: the game. `test_luaapi` runs past 560 s on this machine.


**Merged 2026-12-23, uncut: PR #3** (leaner log, dead code and duplicate helpers out, `edu.remove_field` clearing every matching line) **and PR #2** (WalhallaZ: a resource in the sea can be moved to its nearest land; its conflicts with the river repair in `mapcheck.plan_fix` resolved, each rule run once per plan). Full suite on the merge: 56 of 314 fail, none that master does not also fail or that was not a refused local socket or the 900 s limit. Old branches deleted.

**Built 2026-12-23, uncut: small leftovers.** Armory's R turns the way the pointer goes round from every side (it went against it from the front). `transfer_cli.py` writes again: the README's command called `apply_transfer` by an interface long gone; the update of 2026-08-05 on an old branch is brought in, so it writes into the destination with backups and Undo, asking first (`test_transfer_cli`). A string `en.json` held twice is once.

**Planned 2026-12-23: Phases 132 to 141**, from komandorbambaryla's M2EX Total Mod (`upstream/M2EX_TOTAL_MOD.md`). None starts until the user names it; 132a and 132b are bugs in what ships.
**Cut v2.5.6, 2026-12-21**, on the user's word ("and then subrelease with screenshot"): all of master since v2.5.5 (building editor 562b21e3, mount skins f087fed1, modeldb blank names 16b2bc3c, and the entry below). Notes: `docs/releases/RELEASE_2_5_6.md`, screenshots as release assets. Suite: 55 of 313 fail; the 18 not plainly environmental run on a v2.5.5 worktree fail the same there, except `test_luarun`, which passes solo (load); the rest are the known environment (no Third_Age_Reforged, `teutonic` packed, both big mods at 31 factions, sockets, timings). Not tried: the game.

**Built 2026-12-21: reports #22 and #23.** #22 (SSHIM, horse armour in the card maker not the game's): a Textures choice stood for its sheet's first faction, so a kievan_rus boyar rode hungary's rebel horse; it now stands for the unit's owner wearing that sheet, and the viewer's mount prefers the factions it was opened from (`v3.factions`, `v3AnimMountSkin`; 82e5d174, `test_mount_owner_skin_ui.js`). #23 (Big_Map, Novgorod brought from Teutonic, follow-up to #19): the engine draws a model with no texture row for the faction invisible; `factionbring._lay_skins` now also skins the owned units' officers, mounts and descr_character battle_models, and `_lay_banners` points the new faction's descr_banners_new.xml rows at the banner art brought for it (5e81c165). Its shields: `_lay_shields` cuts each out of the source mod's sheet onto a page of its own, with the source's mask bits, for every culture, and appends page and sprite to the sheet the game reads for this mod (`spritesheet.add_page_sprite`, `game_bytes`: own, own packs, or the game folder the mod is in, never the settings' install); the shield checks and the audit's repair read that sheet too (ef12d8af, `test_factionbring_shields` 18, `test_factionbring` 39 on the real Teutonic packs). Page layout and mask per the vanilla source (culture, then culture 0; bit y*w+x, low bit first, no bounds check). #22 answered and closed, #23 answered, the Discord thread tagged Fixed. Not tried: the game. Then, on the user's word, a whole Novgorod bring checked against the other factions before the cut: onto a copy of the base game's own files (29 units transferred, every card, info card, skin, character type and recruit pool there) and onto a copy of SSHIM with `jerusalem` taken out of its roster (text files copied, art linked, the real SSHIM's 37,845 files unchanged after). The audit found two more gaps, both fixed: a mod with no loose `expanded.txt` got no `{NOVGOROD}` (the clone now starts from the compiled one the mod or its game folder ships, `factionclone._compiled_text`, `gamepack.lookup_own`; the bring reads the source's texts out of its packs, `_texts`/`_lay_text` via `_strings`), and SSHIM's cumans banners are named after the aztecs slot, so Novgorod kept them (`_BANNER_KIND` matches faction/royal banners by kind). `test_factionbring` 40, `test_factionbring_shields` 21. Left by design: the campaign start (descr_strat), Teutonic's own loading logo is russia's.


**Built 2026-12-19, uncut: the mount a faction wears** (a user on SSHIM: "i'm only provided the english mount despite requesting the lithuanian mount"). Two causes. The gallery tiles always drew a model's first skin: they now take a faction (`galFac`, the list in the Models editor's gallery and Unit Transfer's Model entries / Mounts; Armory's import follows its own faction filter), and a model with no skin for it says so on its tile. And a mount may list no skin for a unit's owner, for which the game has none to fall back on: SSHIM's Dievas Guard (Lithuania only) ride `mount_royal_marka`, with nineteen factions' skins and not Lithuania's. A transfer now gives every faction that rides the mount a skin (`transfer._mount_owner_skins`): the owner's own off a mount drawn on the same sheets, else the mercenaries', warned in the plan and changed under *Mount skin* in the dialog. A mount the destination already has is left as it is, with a warning. `tests/test_mount_owner_skin`, `tests/test_gallery_faction_ui.js`. Not seen in the game.

**Cut v2.5.5, 2026-12-17**, on the user's word ("subrelease it"), prepared in a cloud session and finished on the user's machine: the entry below. Before the build the cloud session's horse fix was tried on the installed SSHIM and did not hold: 28 of the 36 `fs_horse_marka` files were still refused, `stand_a_idle` (v2.5.4's fix) among them. They have no gap: every position offset is one position block too high (walk: 21 keys, 252 bytes) and points at the pivots, while the positions follow the rotations straight on; walk and run also start their times one frame in. `casanim.read_anim_bytes` now tries that reading last (`_decode(..., straight_on=True)`), all 36 read, and Feudal Knights sits in the saddle in the card maker (v2.5.4 loads no horse action for him). One string in all seven languages, `test_casanim` 42. Also tried on SSHIM: the preview opens in England's or France's skin by where the unit was opened, and full screen lies side by side. Suite: 54 of 308 fail, all 54 also on v2.5.4 (no Third_Age_Reforged, `teutonic` without two files, SSHIM new since v2.5.4). Notes: `docs/releases/RELEASE_2_5_5.md`, two screenshots as release assets. Not tried: the game.

**Built 2026-12-17: SSHIP riders off their horses, faction skins in the 3D preview, full screen.** #17 again (a user: "most horses in SSHIP have riders not on the horses"): the reporter's page log shows every `fs_horse_marka` action but the idle refused for *its key times do not start at 0 and rise*, so no horse action loaded and the rider was never carried. When every layout fails the strict reading, the reader now tries each again as the game reads: rising times shifted to 0, others spread over the header's length, and a gap before any node's rotations or positions read where its offset points; every other check holds, the chunk list landing on the last byte among them (`casanim.read_anim_bytes` second pass, `_even_times`; `test_casanim` 38). The card maker's mount load tries the horse's idle and other actions when the matching one fails (`armAnimMountLoad`). (Not the real cause: see the entry above.) Unit editor: the 3D preview opens in the skin of the faction the unit was clicked under (grouped by faction), else a ticked sidebar faction that owns it, else its owners in order (`edPrevFactions`, `v3Mount(..., factions)`, `v3SkinFor`). Full screen (the editor's and BMDB's panels): side by side, the controls full height, no grab bar; stacked, the controls wrapped into a second column the canvas pushed right frame by frame (checked in headless Chromium, before and after). Two strings in all seven languages. Not tried: the game, the app on a real mod.

**Cut v2.5.4, 2026-12-14**, on the user's word ("finish up any loose ends then subrelease with screenshots"), after they saw the ballista bolts land in the game: all of master since v2.5.3 (the entry below and the 2026-12-09 path-length one). Loose ends first: `test_projectile_area` strips the `wartower_grape` the user's real transfer put into Reforged from its copy; `test_base_game` section 7 runs only with Crusades installed too (it transfers into the files that step copies; with `teutonic` alone it raised NameError). Notes: `docs/releases/RELEASE_2_5_4.md`, two screenshots as release assets (card maker's mount rig, the Animations tab on the base game). Full suite: 40 of 308 fail; run on a v2.5.3 worktree, 36 of them fail the same, and the other 3 (bmdb_http, sprites_http, stratart: WinError 10013) pass run solo; `test_projectile_area` was this cycle's and is fixed. The suite count rose from 24 because `teutonic` is now installed without its `export_descr_buildings.txt` / `descr_sm_factions.txt` (factionaudit, spritesheet, unit_view and others). Not tried: the game, beyond the ballista.

**Built 2026-12-14, uncut: reports #16 to #20 and a user's list.** #17: a horse `.cas` whose position block starts after a gap now reads (`casanim`, 508bb241). Card maker: an IK rig for horses and elephants built from the mount's own skeleton, with the rider and a few starter poses (`crMountRig`, `crSolveMount` in cgrig.js; 62b4dd52). #16 (a spear troll's arms): Armory plays a new kit at once and fits a man's actions to the model's skeleton: positions rebased, root motion by leg depth, each limb aimed where the source's points (`animslot.fit_root`, `fit_rest`; c2f78018, 7159235a). Body presets are now shapes copied from DaC EUR's own skeletons (`data/body_shapes.json`: troll EUR_Troll_Slow_Mace, dwarf MTW2_Dwarf_Mace, goblin MTW2_Goblin_Mace as the Blue Crag goblins), not plain scales (bbcd3e37); #16 answered and closed. #19: Add a Faction from a Kingdoms campaign reads the faction's art and names out of the campaign's own packs and gives every shared model a skin for the new faction, so its units are no longer invisible (`factionbring._packed_art`, `_lay_skins`; e5221e3d; real Teutonic: 148 art files, 52/52 models). #20, partly: Armory's Rename with an apostrophe, and a generals target already wearing the model no longer blocks the write (8486ec74). The strat-model crash itself is not reproduced (lead: our texture is 2:1, every game strat texture square); his project and .cas files are to be asked for. A mod on the base game's animation packs had no *Edit this action*; *Give this mod its own animation packs* copies the four files in (54 MB), one Undo (`animpack.apply_own_copy`, `tests/test_anim_own_packs`; ec2ee9ed). #18: Transfer's Apply said "internal error" after a write that had worked (`dest` undefined in `_apply`), and a typed `dictionary` or `type` now carries through the whole transfer (ca3b41cb, `tests/test_server_apply`). Ancillaries: the game's own pictures are found and shown out of its packs, no unpacking (5a8fcfb9, `test_ancillaries` 91). Replies to #17, #18, #19 and #20 are drafted, not posted. Every new string in all seven languages (Codex). Not tried: the game. Later the same day, a user's elephants with their own animations, tried on DaC's Blue Crag Ballista Tower into Third_Age_Reforged: the Transfer screen's field editor flagged `engine orc_tower` as not defined though the transfer copies it (`gfComposerCreates` now lists the engine and the unit's projectiles; 16792a53, `test_guided_fields`). The bolts fired and never landed: `wartower_ballista` self-explodes into area effect `wartower_grape` (three `wartower_shot`), and neither came across; its models pointed at `mods/Divide_and_Conquer_EUR/data/` and were not copied. A projectile now names its area effects (`area_effect`, `self_explode` word 4, `airburst` word 2); the transfer follows them through `descr_area_effects.xml` to a fixed point, adds, reuses or keeps-with-a-warning each, copies the models and the textures their `.cas` names, and rewrites `mods/<src>/data/` to the destination (`projectiles.AREA_KEYS`, `transfer._plan_area_effects`, `_projectile_textures`; f28e78ff, `tests/test_projectile_area` 12). Five strings in all seven languages. **Tried in the game by the user: the bolts land.** The crash log the user forwarded for a Crag Siege Trolls transfer (`Primary skeleton is not defined for soldier crags_crew`) is not reproduced: the same transfer brings the skeleton here; the reporter's Report output is wanted. #21 (R-20261214-3D02B6, DaC Feanorian Lancers) is #18's false "internal error" on v2.5.3, fixed by ca3b41cb; the transfer itself went through.

**Built 2026-12-09, uncut: modeldb path length.** A Keyforce unit (`mordor_t3_morgul_archer_ug2_v1`, Divide and Conquer) crashed the game as a battle loaded it: its modeldb texture paths ran to 113, 120 and 127 characters, the 113 and 120 textures opened, then the crash; the same files under a shorter name (101) load. The longest path elsewhere in DaC is 105. The vanilla source reads these paths into `std::string`, so the exact limit is somewhere in 121 to 126 and untried. Health's `modeldb.path_long` (`crashrules.py`, `PATH_SAFE` 120, `PATH_CRASH` 127: fatal from 127, a warning in between) and the Armory install's plan warning (`armunit._path_note`, the entry's `_attach_normal.texture` path, its longest) say so; `tests/test_pathlimit` (10). Two strings, in all seven languages (Codex), "character" exempted from the termbase (letters, not a person). DaC today: no finding. Not tried: the game on a 121 to 126 path. Same day: a bow baked from a `.glb` (no bone table of its own) weighted to `bone_bowstring` went wholly rigid on `bone_weapon01`, its left hand lost, because the bake fell back to the plain table; with no source table and the pieces on bow bones, `armbake.bone_table` now takes `bowbones.STRING_BONES` (install still makes it rigid for a plain bow skeleton). `test_bowbones` 10. Not tried: the game.

**Cut v2.5.3, 2026-12-09**, on the user's word ("ship the subrelease with screenshots"): all of master since v2.5.2 (the Animations tab, Bulk stats, Transfer's Model entries / Mounts views and Mount only, Armory faction skins and Make flagbearer, kept textures, relentless kit presets, the animation editor's point-every-line save and `no_animdb`, the Turkish Windows and troll-scale fixes). With it, uncommitted work found finished and committed first (36205d3b): with beta off a dropped `.glb`/`.dae` says it needs *Opt into beta features*, in all seven languages, plus a `+`-joined separator in armfac.js that test_i18n caught. `test_armory_reskin`'s node stubs gained `armPieceP` / `armPieceN` (the flagbearer change left them out). Notes: `docs/releases/RELEASE_2_5_3.md`, four screenshots as release assets (Animations tab, Bulk stats, Transfer Mounts, Armory faction skins). Full suite before the cut: 24 of 304 fail. `test_armory_reskin` was this cycle's and is fixed; the 14 others not plainly environmental (base_ownership, batch_dedup, broken_mod_files, buildings, effects, new_entry_and_cards, keyforce, edit, startup, skelslots, projectzip, stratchar, campstrat) run solo fail the same on a v2.5.2 worktree; the rest are the known environment (Third_Age_Reforged gone, game files, time limits). Not tried: the game.

**Built 2026-12-09, uncut.** Reports R-20261209-CC97D8 (every transfer that ported animations failed on a Turkish Windows: `animpack.game_running` read `tasklist` as text, an undecodable byte left it None; now bytes, `tests/test_game_running`) fixed, and R-20261206-8EB0A1 (already fixed by 92d0ebf3 and 3ff90db5); both answered and closed. A user's spear troll: Animation scale's new skeleton kept a man's bones, because each scaled action was carried onto the base's offsets (`animslot.onto`), so only the pelvis rose; the kit's skeleton is scaled first now, offsets and inverse binds, as DaC's troll skeletons are (`animkit._scale_bones`, test_animkit 66). Kits made before need making again. The Models editor has an **Animations** tab (`animtab.js`, `?go=animtab`): the mod's skeletons, one picked plays on the entry most units wear, with the viewer's own Animations panel; the viewer keeps its panel, with *Open in the Animations tab*. The Unit Editor has **Bulk stats (n)** in select mode (`bulkstats.py`, `bulkstats.js`): Unit Sheets' numeric columns set, added to, multiplied or changed by a percent, previewed, written to the EDU as one Log entry with Undo through `sheet_native.plan_draft` / `apply_plan`; `tests/test_bulkstats` (7). Both tried in the app on DaC (bulk stats previewed, not written). New strings are English only: the translations are binned for later. Not tried: the game.

**Cut v2.5.2, 2026-12-05**, on the user's word ("subrelease it with screenshots"): all of master since v2.5.1. Armory Studio reaches past the EDU: Characters and Mounts import views and install targets (`armtargets.py`: a faction's generals or captains in `descr_character.txt`, a mount repointed or copied in `descr_mount.txt`), the Unit Editor's general's-own-model box on a `general_unit` bodyguard, strat models built from a bake (`stratbuild.py`, ported from the user's Blender kit; a DaC battle model reads back within 1.5e-8) and `.cas` opened from disk, siege engines listed, opened with the texture the mesh names and installed (`armengine.py`: the target engine's LOD record with its texture slots repointed; dying and dead models kept), and Reskin mode (`armreskin.py`, `armreskin.js`: dye painted inside each part's UV triangles, saved as the ticked factions' texture through `edit.plan_bmdb`; the mesh never written; pulling and mesh edits refused; the project restored on leaving). Bows (`bowbones.py`): the bake takes a source bone table holding every bone the pieces use, a string bow on a plain table goes rigid on `bone_weapon01`, and install converts it for a plain bow skeleton or warns on any other (survey: all 126 vanilla bow entries rigid on weapon01, 167 of DaC's 248 on `_String` skeletons). Clean up moves removed files into the backup instead of copying them twice, Cancel works during copy-out, the orphan walk uses `os.scandir` (DaC 2.5 s to 0.2 s). Report R-20261204-C80C27 (a saved Armory piece past the model's groups) fixed and closed with a reply. Notes: `docs/releases/RELEASE_2_5_2.md`, five screenshots as release assets. Full suite before the cut: 47 of 295 fail; 23 the known environment (Third_Age_Reforged gone, socket refusals, Reference files, time limits), nine more from the 2026-11-30 list, `test_i18n` on another session's uncommitted strings, and the 14 others run solo here and on a v2.5.1 worktree fail the same on both or pass solo (timing under load); the one i18n failure that was this cut's (a `+`-joined sentence in packs.js) was fixed before the build. Same day, on the user's word ("make this more of a dropdown, replace the zip"): Reskin's faction chips became the Unit Editor's faction dropdown (`facCheckRow` in a `details.drop`, no new strings), the tag moved to that commit and the zip and the Reskin screenshot replaced on the release. Built from a clean worktree at the cut commit, so another session's uncommitted `v3anim.js` / `en.json` work is not in the zip. Not tried: the game.

**Cut v2.5.1, 2026-12-03**, on the user's word ("take screenshots of the features and subrelease and post on discord too"): all of master since v2.5.0. Five pieces put behind *Opt into beta features* first, on the user's pick (6f3aad93, `tests/test_beta_gates`; *Normals* gated there, then left open on the user's word: "normals dont make that beta"): the Clean up dialog's *Organise into folders* and *Identical textures*, the card gallery's *Into the mod*, and `.glb` / `.dae` animation import (`.ms3d` shipped in v2.5.0 and stays open). Notes: `docs/releases/RELEASE_2_5_1.md`, three screenshots (card maker presets, texture converter, Unit Sheets Base stats) as release assets. Full suite before the cut: 40 of 289 fail, all environmental; `test_animentry`'s two checks still expected the old lower-casing and were updated (3107b3c8), and the ten others not in the 2026-11-30 list fail the same on a v2.5.0 worktree.

**Built 2026-12-02, uncut: a user's list (pasted by the user).** A skeleton name keeps the case typed: the Models editor's animation records lower-cased it (`edit._clean_anims`, `edAnimSet` in editor.js) and `modeldb.rewrite_animations` skipped a case-only change, so a retyped `MTW2_...` was saved as `mtw2_...` and the game crashed on the missing skeleton; the mount type alone is still compared case-blind, and Probe warns when the pack spells a skeleton otherwise (`eng.edit.skeleton_case_differs`); `tests/test_skeleton_case` (9). Building editor: bulk edit's *Copy n* puts every ticked recruit pool on the clipboard (`state.capClip.items`, a row's 📋 is a list of one) and *Paste n pools* adds them to another building's tier, skipping units it already trains; the upgrade path folds on its own (`bld.path`, closed until opened, remembered). Transfer: the Factions table folds (`tr.factions`, the heading counts rows needing a look) and a pick is remembered per source and destination pair (`settings.faction_maps["src>dst"]`, sent before the unit's own picks), with *Forget them*. Tried in the app on DaC: 3 pools copied out of Barracks and pasted into Stables (not saved), the path fold, the faction picks carried to a second unit and forgotten. Not tried: the game. Same day, on the user's word: the viewer's animation editor *Cut out keys a to b* takes a stretch out of the middle (`animedit` edit `cut`, numbered as the file has them as `trim` is; the keys after close up one key's step apart; at least two must stay); `test_animedit` 33; tried through the app on DaC's MTW2_Mace walk, 19 keys to 16 (0.9 s to 0.75 s). Unit sheets are a mode of their own too (`sheets` in MODES and `modfiles.MODULES`, `?go=sheets`), drawn full width with no unit sidebar; the Unit Editor's and Buildings' button still opens them as a dialog (`usHost`, `unitSheetsFrame` in unitsheets.js). Tried on DaC: the mode, the address, the dialog from the Unit Editor. Then, on the user's pick ("Gaps vs original MUG"), the Designer was compared with the original MUG builder: twelve gaps written up as Phase 131 (ROADMAP), smallest first, none built. Also asked: a bulk stat changer in the Unit Editor; the sheets' mass edit already sets, adds, multiplies and takes a percent over filtered units, so whether a second one is wanted there was put back to the user.


**Built 2026-11-29 to 30, uncut: Phase 130, the user's eleven-item list** (write-up in `ROADMAP_ARCHIVE.md`). 130a: every `<input type=file>` hidden behind a translated button (the browser drew its own in French); `test_web_modules` fails on one left visible. 130c: the unit picker's faction filter reads "Name (code)" (`facLabel`, the card maker's `cgFac`). 130d: `imgZoom` (core.js) shows a card big on its own layer, from the unit editor's card slots (top-right ⤢), the picker's tiles and the card maker's card; Esc closes only it. 130e: the unit editor's card dialog has *Create in the card maker…*, a new tab on `?go=cards&name=<unit>` (`navGo` loads it with `cgUnitLoad`). 130f: in Unit Sounds a donor picked plays one of its lines (`vxSample`), and a 🔊 beside it plays another and lists them all. 130k: the Models editor's *Texture converter* tab (`texconv.py`, `texconv.js`, `/api/texconv/plan` and `/apply`): a folder of PNG/TGA/JPG/BMP/DDS to .texture (as Armory's export writes a sheet), or .texture to PNG, TGA or DDS (the header only taken off); beside the source or into a folder, never over a source, existing targets kept unless asked; `tests/test_texconv` (15). Tried in the app on DaC: the picker filter, the route, the big card, a donor's wav (78 KB), two pictures to .texture. Later the same day: 130g (*Normals* on each model entry, `normalregen.py`, `test_normalregen` 13), 130h part 1 (the Clean up dialog's *Identical textures*, `bmdbdedupe.py`, DaC 126 copies / 216 MB, `test_bmdbdedupe` 10), 130i (`IK shoulder <side>` controllers, the kit's poses unchanged), 130j (the bone panel's *Rings*). Every string in all seven languages (Codex). 130b: the viewer's grip saved the stage height under the panel width's key `v3_dock_px`; now `v3_stage_px`. 130h part 2 (2026-11-30, the user: "do faction wise not culture wise", and custom folders of units): the Clean up dialog's *Organise into folders* (`bmdborganise.py`; DaC 27 faction folders, 575 files; files renamed in place, Undo moves them back; `test_bmdborganise` 14). Suite 2026-11-30 on efe32482: 43 of 287 fail, none from Phase 130: 15 raise "no data/ folder under ...\Third_Age_Reforged" (the folder is gone, the registry still lists it), 6 hit WinError 10013 (a socket bind refused on this machine), 22 others, of which test_bmdb, test_bmdb_http, test_edit, test_edit_http, test_edit_models, test_campfiles, test_factionclone and test_unit_rename_refs build on Reforged and fall to DaC, test_mapcheck and test_mapquery miss time limits, test_cas, test_mesh, test_meshwrite and test_gamepack want install files. The 22 others and 4 of the 21 above were run on c8a9cf5b (before Phase 130) and fail the same there; the other 17 stop on the missing folder or the refused socket before any toolkit code runs, and were not re-run. Passing: transfer_rollback, web_modules 145, i18n 45, armory 125, voices 14, texconv 15, normalregen 14, bmdbdedupe 11, bmdborganise 18 (the last three through the Log's own Undo). Put Third_Age_Reforged back (or point those suites elsewhere) before trusting a full run.

**Built 2026-11-27, uncut: Phase 129a-d, card maker presets** (the user's "next update" of 2026-11-25). A preset is the card's settings a unit does not own (`CG_COPY_SKIP`), for one or more skeletons (none: any; an old single `skeleton` is read as a list) and optionally a culture or faction; a skeleton may have several, and a run's *Random* picks among a unit's equally fitting ones (`cardpreset.fitting`, the plan's `choices`), else the first saved; kept in `config/armory/card_presets.json` (`cardpreset.py`, `/api/armory/card_presets`, `/save`, `/delete`, `/plan`); the skeletons offered are the mod's, most units first (DaC: mtw2_fast_longbowman_string 131, mtw2_swordsman 109, mtw2_spear 81). A rig pose keeps the preset's bones (`rig.autoFor` `~keep`), an animation pose its action and time (`c.animAct`). Make cards: a faction's, a culture's, every or picked units, one named preset (on its skeleton unless unticked) or each unit's best (skeleton, then faction, then culture: `cardpreset.best`), units with a session left alone; each loaded, drawn once its textures are in (`live.skinP`), saved as Save does and kept as its session, with progress and Stop. The Gallery (`cgpreset.js`) shows every unit with a session, its saved card (`/api/armory/cards/png`); a click opens it for edits, Back to the gallery saves it. Tried in the app on DaC: 3 spear cards in 3.4 s, a faction run matching only its spear units, Stop, open, edit and back. `tests/test_card_presets` (35). Random tried on six spear units: both presets drawn, each card with its own camera. 129d: the gallery's *Into the mod (n)* checks every card shown through the edit door, then *Write n cards* puts each into its owners' and the mercenaries' folders, one Undo per unit (two DaC cards checked; Write not pressed). Not tried: the game.

**Also 2026-11-27, uncut: Armory.** The animation scale is kept in the project (`animScale`), so Ctrl+Z and Ctrl+Y step it, with a Reset button and X / Y / Z always shown; the export's Body scale has *Custom (X / Y / Z)*; a new or opened session drops the old skeleton and action. 128d built the same day: *Load animation* in the model viewer takes a .glb first, a .dae or .ms3d for older tools (`animimport.py`, axes measured against the skeleton's pivots, an exporter's rest frame left out; `tests/test_animimport` 11). 128e written into DaC on 2026-11-28 for the user to look at in a battle: Golden Hall Swordsmen (Rohan) stand in the .ms3d ready idle with the sword hidden while idle, on two kits of their own (`ut128e_golden_hall_body`, `ut128e_golden_hall_sword`); four Log jobs undo it. In the game the hide did nothing (the sword was weighted to the hand), so 128h (ROADMAP) was built the same day: the sword weighted to `bone_weapon01` and hidden at rest 50 m off, shown in the 36 attack and defend actions (`weaponrest.py`, `tests/test_weaponrest` 19), written for Golden Hall Swordsmen as a fifth Log job. After two rounds in the game (the sword rests on the hand itself when it followed the hand; charge, brace, the ready stance and melee steps show it: 80 actions) the user called it perfect, and the model viewer's *Hide at rest...* panel was built on 2026-11-29.

**Built 2026-11-25, uncut: card maker and Armory Studio, the user's eleven-item list.** Animation Scale saves the whole skeleton: every action scaled into a new skeleton `<base>_<tag>` as one kit job and one Undo (`animkit.plan_kit(scale=)`), the base untouched; presets Troll 2.1, Dwarf 0.86/0.75/0.86, Goblin 0.89, measured on DaC's own skeletons against MTW2_Mace (`ARM_BODY_SCALES`, armanim.js); the scale stays from one action to the next. Armory's export has a Body scale: the new entry plays a scaled kit of each of its clone's skeletons, made on write unless the mod has it (`armunit._scale_steps`, `NewModel.skeletons`). A baked mesh weighted to `bone_bowoffset`/`bone_bowstring`/`bone_sling` cloned from an entry whose skeletons lack them takes an archer's entry instead (`armunit._bow_fix`). Armory's hover, click and box hit the posed model while an action plays. Card maker: Mounted off stands him on foot, on a foot skeleton carrying his weapon when his entry has no foot set (`animview.foot_skeleton`, `/api/model/foot_set`); a Mount action list beside the rider's; the range sliders end to end; Secondary greyed for a unit with none; one texture choice a texture with its factions listed, in the card and in the picker's preview; a new card can start from another unit's session (camera, lights, pose, finish; not its parts). Report R-20261125-9D61F6 (an export page crash in Firefox, no words, no message logged): the page log now keeps an error's message. Left for next: setups per skeleton type and bulk cards in a gallery (the user's "next update"). Not tried: the game.

**Built 2026-11-24, uncut: card maker and Armory Studio round.** Card maker: one docked Models viewer in the unit picker (Mounted only seats him; a model with foot skeletons only borrows the unit's riding model's skeletons, `cgRideEntry`), an elephant's driver and riders on their `descr_mount.txt` spots (`cgCrewLoad`, `a.crew` in `armAnimPose`) with a Crew row, Camera and Experience overlays, a click again picks the next object or bone under the pointer, the Save menu's card gallery, Apply now, Open in the unit editor, a Mercenary tile and faction names, texture retries and Reload textures. Armory: the bar in boxes, Bones by T-pose, the UV editor's edge/face modes, Show UVs, right-drag pan, the Sheet/M2 view pair, Edit Mode, following the selection; one object to the library (`part`); the pre-render panel draws a 512 px bake preview (`armlit.bake_objects(preview=)`); the TpacTool export button is gone (its dialog code stays: `armLitCycles` reads its settings). The RMCE credit is back (GPLv3). Not tried: the game, the elephant crew's look.
### Next up
**Built 2026-12-02, uncut: Phase 131, the Designer against the original MUG builder** (the user: "start 131", "finish all of 131"; write-up in `ROADMAP_ARCHIVE.md`). Climate heat and bow culture choices, the missing overrides (new designs start upgrade costs at the original's 75/100), a stats summary, SS6.4 CSV row and header, art direction notes as `;` lines, runtime JSON and pool snippet exports, refusals in words (Royal Retinue with Guards, Garrison under SSR, duel/duelist, spear_bonus_X, stagger chance), weapon attribute ticks, unit attributes in six groups, new and delete in the preset editor, soldier mass, hit points, move speed and mount effect. `sheet_ops.FIELDS` gained `soldier_mass`, `health`, `mount_health`, so Unit Sheets show them. Tried in the app on DaC; not in the game. **Next: major V, the translations**, per `ROADMAP.md`. The bulk stat mode was wanted (built 2026-12-09).

**Built 2026-11-25, uncut (goes out with v2.5.0): Lighting settings, Light Bake / PBR Bake, Render mode.** The panel (was Pre-render lighting) has two bakes, `armory_lit.bake`: `light` (`armlit.py`, the key light plus up to three `lights`, sun or point as the card maker's: `armlit.lamps`, `LAMP_CENTRE` (0,1,0), falloff 1/(1+0.08 d^2), a point's shadow cast from the centre's direction) and `pbr` (the Keyforce Cycles bake, `armLitCycles`, its Manual Bake settings edited in the panel through `armLitKfHtml`). The bar's *Render mode* (`armory_render_mode`, off by default) draws `armLitMode` 1 (Light Bake live) or 3 (the Cycles look: `cycleslook.py` + `kf_look.py` + `armcycles.js`, measured in Blender only once Render mode or the open panel asks, `armLitPbrWanted`); a baked object is mode 2, its texture as it is, Render mode or not, and a bake turns Render mode off. Programs per light (`armUseProg`: plain / light / pbr / both), since ANGLE's D3D runs both sides of a branch that samples textures: 1080p about 6 / 11 / 26 ms a frame here. Shadow atlases rebuilt only on a change. Import previews use the chosen bake's light without shadows (`galLitUse` / `galCyUse`). Objects that share texels bake to separate files (`armlit._apart`: greedy grouping on half-size coverage, `SHARED` 2%), the rest stay together: Downloads\Test's wretch, 54 objects, is 12 files in ~39 s (one file per object was 54 files, 70 s). Light Bake's *Unstack mirrored halves* (`armory_lit.unstack`, off by default) gives islands of one file that share texels a layer each (`armlit._layers`): the lit PNG is K sheets tall (`_x{K}` in its name, since the page caches by path), the bake returns each object's new UVs, the page writes them as `pc.uv` and keeps `lit.uv_before` for Remove, a later bake (`_source_obj`) and the live preview (`armLitPiece`). `/api/armory/texture` lets a tall PNG keep each layer at the usual size. On the Guldur arms the mirrored side went from 4.2 to 1.4/255 off the live view. Checked against the live view on Helmet.glb: 3.2/255 off after blurring, of 28.7 the light adds; the dark wretch ~3/255. The texture-files bake (`pbrOpen`, `pbrbake.py`, `/api/armory/pbr_bake`, `test_pbrbake`, the `armory.pbr_*` strings) is deleted at the user's word, as is the panel's separate *Bake in Blender (Cycles)* button. Tests: `test_armlit` (42), `test_cycleslook` (20), node `tests/test_armory_lit_ui.js` and `test_armory_cycles_ui.js` (by hand).

**Cut v2.5.0, 2026-11-26** (tag moved to 99f97995 before it was announced, zip 35.5 MB rebuilt with Jopero's icon from his 512 px original at every size 16 to 256, plus the notes' four screenshots as release assets; posted to #gui-updates with those four and the update follow-up). Before that: **Ready 2026-11-25: v2.5.0**, on the user's word ("make them no longer beta features and now get ready to ship as 2.5 dont ship now"). `__version__` is v2.5.0 and `docs/releases/RELEASE_2_5_0.md` is written; left is build, upload and the Discord post, only when the user says release. In it: the Campaign Map, Armory Studio and the card maker out of beta (no `beta:true` mode left; the toggle keeps the Guided designer and the Lua tab), and Settings' *Let me edit the base game* (`edit_base_game`, `Registry.base_locked` in server.py: lifts the write guard on the game's `data/` and offers it as a destination; the Kingdoms campaigns in `mods/` were never locked). `tests/test_base_game` section 2b.

**Next: major V, the translations**, per `ROADMAP.md`. Major VI (Lua scripts, 120-127) is built, uncut, 2026-11-15: `lua_cli.py`, `luarun.py`, `luaapi.py`, every editor's data, the Scripts screen's Lua tab behind *Opt into beta features*. The tab's editor is CodeMirror 5 (`web/vendor/codemirror`). The guide (`lua/guide.html`) and ten example scripts (`lua/examples`) ship in the zip. Nothing of VI is left.

**Finished 2026-11-14, uncut: Phase 101's last pieces** (101h duplicate animations compared, chosen and merged; 101k one armour-tier panel for the Unit Editor and the Unit Creator; 101l Armory's Install to mod without a bake first; 101m tried in the app, which found and fixed the card maker's art lookup). Also: a renamed transfer's dictionary skips names whose cards are still on disk (user report R-20261113-21FF9B, closed). What 101m leaves for the user is under Phase 101 in `ROADMAP.md`. Left on the schedule: major V, the translations.

**Finished 2026-11-13, uncut: both tracks, 102-108 and 109-116.** 107 (the designer's Mercenary pools, `builder_mercs.py`), 116 (the sheets-designer bridge; recruitment as an editable, importable sheet, `sheet_recruit.py`; the frozen ID column no longer overlaps) and 108 (checked on the base game and DaC, a unit's own custom attributes kept when a design's list is taken, `docs/UNIT_DESIGNER.md`, three example projects). Archived in ROADMAP_ARCHIVE.md. Left for a person: native downloads, clipboard, opening exports in Excel, and the game. Next on the roadmap: major V, the translations.

**Built 2026-11-12, uncut:** Phase 118, Armory Studio's Pre-render lighting: a lit colour texture per PBR colour texture (colour, `_s` spec, `_n` normal, ambient and key light, soft self-shadow), sliders live in the viewport. `armlit.py`, `web/js/armlit.js`. Tried on DaC EUR; a real PBR asset with `_s`/`_n` maps and the game are untried, listed in ROADMAP.md.

**Built 2026-11-06, uncut:** Phase 117 automatic official-release updater; portable installs update at next launch/restart with settings preserved. Source checkouts only check. See ROADMAP_ARCHIVE.md and CODEX_HANDOFF.md for validation and startup-suite limitations.

**In progress 2026-11-07:** editable sheets and EDB balancing (109-116): Phases 109-115 complete/uncut (110-112 and 115 checked in the real app on DaC EUR); 116 real-data checks done, builder bridge waits on 106, browser checks listed in CODEX_HANDOFF.md. Source review: `upstream/EDB_SHEETS_WORKFLOW.md`; implementation checkpoints: `CODEX_HANDOFF.md`.

**In progress 2026-11-08:** guided unit builder integration (102-108, in order, each depending on the one before): 102-106 complete/uncut (the data contract `docs/UNIT_BUILDER_CONTRACT.md`, the calculator and `docs/BUILDER_RULES.md`, the Designer tab in the Unit Editor, portable projects, and since 2026-11-10 Apply to a unit through the Unit Editor and New unit); 107-108 planned, 107 (mercenary pools) next. Source notes in `upstream/SSR_UNIT_BUILDER.md`; checkpoints in `CODEX_HANDOFF.md`.

**Built 2026-11-23, uncut: Delete unit for one faction**, asked for directly ("delete unit only for each faction and not for all ... edit any instances that call that unit for THAT faction only like in edb"). The Unit Editor's Delete dialog has *Delete for*: every faction (the old delete) or one owner. One owner keeps the unit for the rest: `_plan_delete_faction` (edit.py) takes the faction out of `ownership` and every `era` line (an era line it was alone on goes), and `unitrefs.remove_for_faction` takes its name out of an EDB recruit/retrain line's `factions { }` list, drops a line whose list held only it, and drops the unit lines of that faction's armies in every `world/` descr_* file. Left and said: a `not factions` list, a line joined with `or`, and a line that reaches the faction by culture or no list (the ownership line already stops it recruiting there). Scripts and Lua are reported, never cut; mercenaries, rebels, the voice bank, the text entry and the models are not the faction's and stay. The icons box takes only that faction's card and info card. The only owner is refused (that is deleting the unit). One Undo for all of it. `tests/test_delete_faction` (27). Same day, Mylae's editor fetched to **bc6d969** (2026-11-22, 7 commits): a political map view with hairline province borders, `can_homeless` on the faction screen (we have it since 96a), a campaign-names check (our `loc.missing` covers it), export fixes in his browser storage. Nothing ported; the reviewed SHA is unchanged.

**Cut v2.4.14, 2026-11-20**, on the user's word ("also subrelease"), so the Black Numenor Keyforce import zip's sprites come across: the model-folder import now copies the .spr files an entry names (a01951ad). With it, on the user's word ("commit those into the release"), the PBR bakes left uncommitted since 2026-11-14: `pbrbake.py` and Phase 119a-d (`keyforce.py`, `vendor/keyforce/`), checked first on Black Numenor (bracer_b, chest_b, gloves at 1024: within 1/255 of the add-on's own Automatic Bake, alpha identical). Built from a clean worktree of the commit, as v2.4.13 was, so nothing uncommitted got into the zip. Releasing stays on request only.

**Cut v2.4.13, 2026-11-17**, on the user's word ("subrelease it too"), after a user's report that bringing building lines into kirsi_biggermap_medieval2 refused it for having no export_buildings.txt (fixed on master in ee9278d0). All of master since v2.4.12, built from a clean worktree of the commit so the uncommitted Keyforce/pbrbake work stayed out of the zip. Releasing stays on request only.

**Cut v2.4.12, 2026-11-12**, on the user's word ("subrelease new version"): all of master since v2.4.11, screenshots of the sheets, the designer, transfer's Factions section and Faction models as release assets. The first release with the update manifest: v2.4.11 and older need one manual download. Releasing stays on request only.

**Cut v2.4.11, 2026-11-06**, on the user's word ("subrelease our latest changes"): all of master since v2.4.10, with Codex's uncommitted Armory export work (island scale to 1000%, S to scale, undo on the UV step, bake progress, an existing export found, the install-folder picker, zero-alpha normals kept) reviewed and committed first. Before it, v2.4.10 on 2026-11-04. **Next: major V**, the translations. Releasing stays on request only.

**2026-10-30: Polish repair pass complete; still unoffered.** All 9,739
catalogue IDs/forms directly reviewed, including 382 plural objects; 4,875 IDs
changed versus the parked draft. Full terminology, integrity and strict audit
checks are clean. Internal controls/handlers, native tooltips, Home readiness,
card/cache labels and viewer error translation repaired. Verification and review
limits are recorded in dev/i18n/pl-review.md. Native-speaker sign-off is not
claimed; raw transfer diagnostics/logs still use English. The earlier instruction
not to ship Polish remains in force. No promotion or release.
Verified 2026-10-31: 847 strings or forms respaced to the English's edges and
tag spacing (69 joined pieces had lost their leading space), one dropped
sentence restored; the 85 new English strings filled in German and Spanish;
`tests/_webtext.py` reads `ttCode` and `ttTitle`, so `test_mapfe` passes.

**2026-10-30: Polish (88i) pulled from Settings, not shipped**, on the user's
word ("dont ship polish for now"). The 2026-10-28 draft (9,633 IDs, checker
clean) was machine translation (NLLB-600M and Google Translate) and an audit
found it unfit: wrong meanings ("Press a key" as a door key), dropped
sentences, 310 strings that lost their emoji or symbols, 647 with spaces put
inside tags, 1,602 with their edge spaces changed, broken plurals. The
catalogue is back in `dev/i18n/pl.json`, the work location, so it is not
offered and not in a release zip. 88i is open again: it needs a real
translation pass, not fixes. Turkish (88l) has the same kinds of fault, fewer
(145 of 381 plurals with a plural noun after a number, about 400 apostrophes on
common nouns, 127 joined pieces that lost their leading space), and is still
offered.

**2026-11-03: Phase 101, the user's fourteen-item list.** 101a-101g built in a
cloud session (see `ROADMAP_ARCHIVE.md`); a local session with the mods
installed does 101h-101m in `ROADMAP.md`, starting with 101m (try the new UI in
the real app) and 101l (ask which screen "Install" meant). 101r-101x (Delete
following the unit, recruit pools up the chain, M2EX attributes, the game's log,
errors and the console in plain words) also want that look in the real app.

**2026-10-28: Phases 88o and 88l complete as drafts: Simplified Chinese and
Turkish.** Both are promoted to Settings, each 9,633/9,633 with zero catalogue
problems. Turkish is machine-assisted with direct corrections; native review
remains pending. Desktop/narrow review completed for Home, Settings, Transfer
and Campaign Map. Turkish case-handling regression tests added: termbase 29/29,
i18n 37/37, web modules 124/124. See `dev/i18n/tr-review.md` and
`dev/i18n/zh-Hans-review.md`. No release cut. Active translation work is complete;
remaining scheduled languages are listed in ROADMAP Phase 88.

**Cut v2.4.9, 2026-10-27**, one release line from here (see the header). **Next: the rest of 96f, as listed under *Left in 96f* in `ROADMAP.md`** (titles, surnames, the armour button, Transfer's own voice and missing building, the campaign script by pieces, the guild check, community translations a religion from nothing done 2026-11-01, drawing from the campaign map, the area recolour, the art browser, hover cards, the card maker's two pieces, the toolkit's own look, the blocks view, a unit from the usual of its kind and a mod on the plain game 2026-11-02), then read the tester's Google Doc again after the major phase.

**Major III, 2026-10-21**: 96a, 96e7, 96e2, 96e5, 96e6, 96e3, 96e1, and from 96f mod_files.txt and a whole faction from another mod, done and committed, uncut. Next: the rest of 96f, as listed under *Left in 96f* in `ROADMAP.md`. Round two of the feature checklist: all 43 Port, placed in `ROADMAP.md` under Phase 96.

**Cut v2.4.8 and beta 2026-10-20, 2026-10-20**, on the user's word ("go past the guard and subrelease it"). v2.4.8 (map and Armory Studio hidden, `--latest`): each faction's own card in the Unit Editor, borrowed ones marked (100c). beta 2026-10-20 (map and Armory Studio on, pre-release): the same plus Armory Studio's second round (100a-100b, 100d-100n) and the packer's holes and free rotation (99p). Notes: `docs/releases/RELEASE_2_4_8.md` and `RELEASE_BETA_2026_10_20.md`. **Next: major II, the campaign map, from Phase 97.**

**Phase 100 scheduled 2026-10-19, first**, on the user's word ("Add all these as immediate next step to our roadmap"): fourteen pieces, 100a-100n, written up under Phase 100 in `ROADMAP.md`, faults first (100a the weights bug, 100b rig to bones). Transfer weights overwrites the object's weights (`transfer_for` clears them first). **100a done the same day** (the weights fix; see *Phase 100, as it goes*). The cleanup addon is https://github.com/ProJ-Yeet/Quick-Cleanup-Blender-Addon- (for 100n). **100b done the same day** (Rig to bones). **100c done the same day** (each faction's own card). **100d done the same day** (shift-select). **100e-100g done 2026-10-20**. **100h-100i done the same day**. **100j-100k done the same day**. **100l done the same day**. **100m and 100n done the same day: Phase 100 is finished**, committed and uncut; nothing exported after an edit, swap, UV move or Optimize has been tried in game. **Next: 99p**, then major II. **99p done the same day** (see the header). **Next: major II, the campaign map, from Phase 97.**

**Cut v2.4.7 and beta 2026-10-15b, 2026-10-15**, on the user's word ("Add credits ... fix that too and subrelease it"). v2.4.7 (map and Armory Studio hidden, `--latest`): the credits (Mreedmm co-developer for Armory Studio, Demir for the campaign map, Armory Studio 3D by Mreedmm, Lupinemaverick sponsoring), Ko-fi's button on Home (`kofiBadge` in `core.js`, Ko-fi's image with the text link as its fallback), no white band under a folded top bar. beta 2026-10-15b (map and Armory Studio on, pre-release): the same, nothing new on the map or in Armory Studio. Notes: `docs/releases/RELEASE_2_4_7.md` and `RELEASE_BETA_2026_10_15B.md`. **Next: 99p**, then major II.

**Cut v2.4.6 and beta 2026-10-15, 2026-10-15**, on the user's word ("Fix these too and subrelease it"). v2.4.6 (map and Armory Studio hidden, `--latest`): a transferred unit's texture rows all moved with it whatever their spelling, a deleted mounted unit taking its mount and its models with it, no more duplicate mounts, plus everything since v2.4.5 but Armory Studio and the card maker (98a-98f, 95a-95d, folder models, the folding top bar and the scrollbar). beta 2026-10-15 (map and Armory Studio on, pre-release): the same with Armory Studio and the card maker (95e-95m, 99a-99o). From this cut Armory Studio carries `off:true` on a 2.x build as the map does (`core.js`), and the card generator follows it. Notes: `docs/releases/RELEASE_2_4_6.md` and `RELEASE_BETA_2026_10_15.md`. **Next: 99p**, then major II.

**99p, then major II, the campaign map, from Phase 97.** Phase 99a-99o (fifteen requests after the first model out of Armory Studio) was done 2026-10-15, committed and uncut. 99p, added the same day: the packer fills holes and side pockets, and free rotation as an opt-in (written up under Phase 99 in `ROADMAP.md`). Major I (Phase 95) finished 2026-10-14; the first exported model crashed the game, and its cause (the bone table, no mipmaps, two sheet sizes) was fixed 2026-10-15 in `cd6921a1`, not yet confirmed in game. German and Spanish stay complete: a new string is translated in both in the commit that adds it.

**Cut v2.4.5 and beta 2026-10-11, 2026-10-11**, on the user's word ("Can you fix this and subrelease it"). v2.4.5 (map hidden, `--latest`): Replace image works for a file under `data\ui` (`q1` escapes backslashes), the meshes no entry names in the Models Editor, the modeldb code view of an entry with an animation record. beta 2026-10-11 (map on, pre-release): the same, nothing new on the map. Notes: `docs/releases/RELEASE_2_4_5.md` and `RELEASE_BETA_2026_10_11.md`. **Next: Phase 95 from 95a.**

**Meshes no entry names, 2026-10-10, cut in v2.4.5**: the Models Editor's 3D panel lists and draws them, with guessed and hand-picked textures (see the header). **Next: Phase 95 from 95a.**

**Cut v2.4.4 and beta 2026-10-10, 2026-10-10**, on the user's word ("Fix all these and subrelease"). v2.4.4 (map hidden, `--latest`): the nine screenshot fixes and the modeldb mends. beta 2026-10-10 (map on, pre-release): the same, nothing new on the map. Notes: `docs/releases/RELEASE_2_4_4.md` and `RELEASE_BETA_2026_10_10.md`. **Next: Phase 95 from 95a**, as below.

**Moved to a new machine on 2026-10-06; the schedule is five major phases (I Models Editor and Armory, II Campaign map, III Factions, units and mod data, IV Interface, V Translations). Next: major I, Phase 95, the Models Editor rebuilt around Armory Studio 3D, from 95a** (the user's full spec, 2026-10-06, is written out piece by piece under Phase 95 in `ROADMAP.md`, 95a to 95m; the user's checklist answers are folded in, 16 of 17 ported; parts may come from any installed mod; the one-button kitbash is deferred to a later version). Then majors II to V in order, as tabled under *The schedule* in `ROADMAP.md`.

Before that, as it stood on 2026-10-02: **Cut v2.4.3 and beta 2026-10-02, 2026-10-02**, on the user's word
("subrelease spanish after you finish it"). v2.4.3 (map hidden, `--latest`):
88f, Spanish offered as a draft; the trigger joiner always `and`/`or`; English
out of translated sentences; German complete again; My Changes reopened
before it has loaded. beta 2026-10-02 (map on, pre-release): the same, nothing
new on the map. Notes: `docs/releases/RELEASE_2_4_3.md` and
`RELEASE_BETA_2026_10_02.md`. **Next: 88e, French.** Still English from the
server: the nouns in three engine message families, Home's module rows, one
`mapcheck.py` clause and the terrain names (listed under 88f in `ROADMAP.md`).

**Cut v2.4.2 and beta 2026-10-01, 2026-10-01**, on the user's word
("subrelease the german language"). v2.4.2 (map hidden, `--latest`): 88d,
German offered as a draft, and the transfer fixes (reroute lands files in the
picked folder, a dictionary the destination already uses is a conflict). beta
2026-10-01 (map on, pre-release): the same, nothing new on the map. Notes:
`docs/releases/RELEASE_2_4_2.md` and `RELEASE_BETA_2026_10_01.md`. **Next:
88e, French.**

**Cut v2.4.1 and beta 2026-09-30, 2026-09-30**, on the user's word ("push
everything and subrelease"). v2.4.1 (map hidden, `--latest`): 88a-88c's
plumbing, 89a-89b, 90, 91, 92, 93, 94, the sprite and modeldb fixes. beta
2026-09-30 (map on, pre-release): all that plus 89c and 89d. Notes:
`docs/releases/RELEASE_2_4_1.md` and `RELEASE_BETA_2026_09_30.md`. Full suite
before the cut: 24 of 174 red, the 14 known and ten that read the two mods
installed today (Tsardoms 3.0 and the M2EX EUR in DaC's folder: counts,
findings and one map layer that differ from what the suites measured); none
from the code. **What is left: the translations, one language each (88d German done 2026-10-01, 88f Spanish done 2026-10-02, 88e French next; 88g, 88h, 88j-88l, 88n, 88q-88r and 88s-88t postponed)**, and the in-game
checks listed below.

**Phase 92 is done, 2026-09-30, committed and uncut** (92b last: *Let the
faction recruit them* on the transfer page, pools through the Recruitment
tab's writer, one Undo; `tests/test_transfer_recruit` (13)). With 89-94 built,
**every phase but the translations (now 88d-88t) is done**; what is left beside
them is in-game checks (89b, 89c's radius, 91a/b, 92a-d, 93a's restart from a
normal launch) and the real-world map reporter's answer on province names.

**Phase 92c is done, 2026-09-30, committed and uncut**: *Copy only the skins
the new owners wear* on the transfer page (`own_skins_only`), through the
existing `set_texture_factions`; the plan states the records, files and MB it
saved. `tests/test_transfer_skins` (6). 

**Phase 93 is done, 2026-09-30, committed and uncut.** A console restart runs
on `python.exe` even from a server on `pythonw.exe` (the report's cause), or
says the console waits for the next launch when there is no `python.exe`; the
Home card's screen buttons, the resume button and the side menu are links, so
a middle click opens that screen for that mod in a new tab. **Next: 92b**, then
92c; then only the translations are left.

**Phase 92a is done, 2026-09-30, committed and uncut**, measured on the M2EX
install at `C:/Users/projy/Downloads/EUREXV1/M2EX`. An M2EX mod whose own
`descr_caps_ex.txt` says `model_battle_source text` has its battle models read
from and written to `descr_model_battle.txt` (`unittransfer/modeltext.py`); the
text's mesh distance is the root of the `.modeldb`'s. `tests/test_modeltext`
(23). Left: the Models editor's saves on such a mod. **Next: 92b**, then 92c,
then 93.

**Phase 94 is done, 2026-09-30, committed and uncut**, on the user's word
("complete all the phases aside from language"; Tsardoms 3.0 and an M2EX EUR
were installed for it). The recruit-pool lag is general, and Tsardoms shows it
because its militia barracks has 1,131 pools (DaC 343, Reforged 166): ten ▲
clicks took 4.2 s and take 189 ms now. Most of it was the page-wide resize
observer re-querying the page on a text change, then whole-building
stringify/parse per click. The Unit Editor's pool rows show "= N turns".
`tests/test_bigbuilding` (9). The M2EX EUR's `battle_models.modeldb` had a
hand edit (a stray `v` after a `0`, entry #88 `cardolan_sharpshooters`, line
18689) that the reader refused; removed on the user's word ("remove that v"),
one byte, and the suites that copy DaC's files pass again (transfer_v2,
batch_dedup, transfer_banners, transfer_sprites, buildings).
The M2EX install at `C:/Users/projy/Downloads/EUREXV1/M2EX` has the real
`descr_caps_ex.txt` and `descr_model_battle.txt` 92a waited on.

**Phase 92d is done, 2026-09-30, committed and uncut**, on the user's word
("start next phase"). A transferred unit whose `banner` line names a banner
the destination has not got is planned: brought across into the
destination's `descr_banners_new.xml` (rows cut to its factions, one added for
each owner) or swapped for `main_cavalry` / `main_infantry` (holy: `crusade`;
unit: the line goes), chosen in a new box on the transfer page. The one real
case (Reforged's Bomb Platforms, `main_none`, which Reforged does not declare
either) falls back to the swap and says why. `tests/test_transfer_banners`
(16). **92a waits** on the friend's `descr_caps_ex.txt` and
`descr_model_battle.txt`, which should be asked for. **Next: 92b**
(recruitment set up by the transfer), then 92c.

**Phase 91c is done, 2026-09-30, committed and uncut**, on the user's word
("start next phase"). The faction clone now writes every campaign's
`descr_win_conditions.txt` (the donor's block, its `hold_regions` left empty:
those provinces are the donor's) and `text/campaign_descriptions.txt` (a
title with the clone's name and the donor's description to rewrite, per
campaign). `descr_strat.txt` is still not copied, and said so. Write-up under
Phase 91 in `ROADMAP.md`; `test_factionclone` (107). **Still waiting** on 91a/b's
reporter (their `descr_sm_factions.txt` blocks, the button in game). **Next:
92**, four things another import tool does.

**Phase 90 is done, 2026-09-30, committed and uncut**, on the user's word
("start next phase"). Measured first: every screen at 1280/1600/1920 px times
60-125%, and 375 px. The report was mostly one thing, the 19-tab Minor Files
strip, which never wrapped, shrank its tabs to two and three lines and pushed
16 screens sideways by up to 767 px; and the breakpoints were media queries,
blind to Settings' zoom. Now: `body` is a size container and all twelve
breakpoints are `@container page`; the strip is one row that scrolls in
itself with the path under it; the + New buttons are label-sized in a row;
list and record stack at 760 px of page, the filters at 600; wide tables and
lists scroll in their own box. Walked again: nothing left at any of the 15
combinations. Write-up under Phase 90 in `ROADMAP.md`; `tests/test_layout`
(14). Full suite: 15 of 169 red, the 14 known (the 13 of 88b and
`modeldb_header`) and `test_stratobj`, a time limit under the parallel run that
passes alone; `test_mapquery`'s marker undo fails the same way on `4ff94a11`.

**Phase 89c and 89d are done, 2026-09-30, committed and uncut**, on the
user's word ("continue with next 2 phases"). 89c: every watchtower's reach,
10 tiles as a disc, drawn filled or as an outline (`w`, or the markers
panel), and drawn while one is placed or dragged; the 10 is still to be
confirmed against a tower in game. 89d, the real-world map report: a region
rename planned in 11.3 s on DaC's first try, 1.0 s now (the mod walk's
`stat` per file, `luascan.mod_files`); the unsaved painting was thrown away
by a settlement save such as a new capital, and now follows the map's re-read
(`PaintSession.rebase`); the region panel has **Paint its tiles**. **Waiting
on the reporter**: what "the correct province names" means (OSM
administrative regions, historical names, or a bulk rename), and their own
rename time.

**Phase 89a and 89b are done, 2026-09-30, committed and uncut.** The
translations (88d-88f) come last now, after 89-94, on the user's word ("skip
the languages phases for now and group them move it to later and do the other
stages first"): the new order is the schedule in `ROADMAP.md`. On a mod marked
as running on M2EX, the Resources tab raises no "not one of the 28" finding
and offers **+ New resource** and **Clone**: the record (in the file's own
layout), its name and tooltip as new keys at the end of `strat.txt` and
`tooltips.txt` (their position-read caches backed up and removed for the game
to rebuild), and its icon copied from a donor. Write-up under Phase 89 in
`ROADMAP.md`. `test_minorfiles` (214). **Waiting on**: a new resource seen in
game on an M2EX mod (none is installed here).
Suites run: `test_minorfiles`, `test_i18n`, `test_campaint`, `test_factions`,
`test_modflags` green; `test_codeview` red in `modeldb.entry_spans` (a tuple
compared with an int), one of the 13 already failing before 88b, and untouched
here.

**Phase 88c is done, 2026-09-29, committed and uncut**, on the user's word
("start next three phases", then "finish up this phase only"). The write-up is
under Phase 88 in `ROADMAP.md`. In short: no sentence is joined with `+` or
built of fragments, no plural is made with an `'s'`, and no engine message is
built with `+` or `%` (`dev/checks/i18n_joins.py`, all at zero); a count is
`ttN` in the page and `_i18n.msgN` in the engine; every call passes exactly
the names its string uses (`dev/checks/i18n_params.py`). en.json: 8,074
strings, 324 plurals. `web/i18n/termbase.json`: 189 terms in all 16 languages,
**a model's draft from memory, unreviewed** (267 renderings marked low), and
`dev/checks/i18n_termbase.py`, the checker a translation is held to.
`tests/test_i18n` (37), `tests/test_termbase` (27). Full suite: 14 of 167 red,
each failing the same way on a worktree of the commit before (88b's 13, and
`modeldb_header`, which reads a hand-edited mod file). **Next: 88d**, the
European and Cyrillic catalogues; a native speaker's pass over each
language's termbase column should come first, or at least alongside.
`unittransfer/modeldb.py` had an uncommitted change before this session (a
`blank` entry holding a name, a stray letter after a 0) that is not part of
88c and is left uncommitted.

**Phase 91a and 91b are done, 2026-09-27, committed and uncut**, ahead of
their turn, on the user's word ("my friend said these two files were the
ones that didnt generate right when we made new factions... you can start the
faction phase ahead of time"). The friend sent the mod's `ui/strategy.sd` and
`ui/shared.sd`: both sound, the new factions' shield names simply not in them.
A clone keeps the donor's name, which is; so the new records name shields the
sheets never had (most likely typed as `FACTION_LOGO_<new>` after the clone),
and the game draws sprite 0 instead. Built: `unittransfer/spritesheet.py`
(read a sheet, append an alias); the check in the Factions editor, Health and
the audit's new **Faction shield** row; the audit's Copy from adds the name to
the sheet drawn as the template's shield (the reporter's fix); and the clone
now gives a new faction `FACTION_LOGO_<NEW>` / `SMALL_FACTION_LOGO_<NEW>` of
its own. Write-up under Phase 91 in `ROADMAP.md`. `tests/test_spritesheet`
(44). **Waiting on**: the friend's `descr_sm_factions.txt` blocks for the new
factions (to confirm the value), and the button seen in game after the
repair. **91c** (the three campaign files) is left.

**Phase 88a and 88b are done, 2026-09-27, committed and uncut**, on the user's
word ("continue next two stages"). The write-ups are under Phase 88 in
`ROADMAP.md` (88 is not finished, so they stay there). In short: the page asks
`tt(id, params)` (`ttA` in an attribute, `ttN` for a plural) out of `web/js/i18n.js`, loaded first
after the server's `i18n/catalogue.js`; the engine's messages are
`_i18n.msg(id, template, ...)`, English strings that carry an ID, swapped on
the page in any language but English; Settings > Display has *Interface
language* (English, and the two pseudo-locales `en-XA` and `ar-XB` for
testing, until 88d adds real ones). **8,027 strings, about 60,000 words**, in
`web/i18n/en.json`: 6,289 for the interface and 1,738 engine messages.
Moved by two codemods (`dev/checks/i18n_extract.py`, `i18n_extract_py.py`),
every rewritten literal proved identical in Node; every screen's text
compared with a worktree of `2c5d589b` (identical but for two timings and the
new picker). `tests/test_i18n` (34) is the lint and the runtime's checks;
`tests/_webtext.py` puts the English back for the suites that read a
module's words or run it in Node (ten of them patched). **Next: 88c** (join
714 sentence fragments, turn 130 `+ 's'` plurals into `ttN`, give IDs to 159
engine messages built with `+` or `%`, then the termbase). Full suite: 13
of 164 red, the same 13 that fail on `2c5d589b` with the mods installed now
(campmap, campstrat, campview, codeview, effects, health, hordestart,
import_follows_move, mapcheck, mapquery, modelexport, stratchar, v3anim);
ROCSS is no longer installed, so its suites skip.

**Cut v2.4.0 and beta 2026-09-26, 2026-09-26**, on the user's word ("finish up
all animation work and then release it this time to 2.4 for the official one.
beta stays as beta"). v2.4.0 (map hidden, `--latest`): Phases 77-86, the three
transfer fixes (factions, a missing shot effect, the soldier ceiling) and the
renamed `banners.js`. beta 2026-09-26 (map on, pre-release): all that plus
Phase 87a-87h. Notes: `docs/releases/RELEASE_2_4_0.md` and
`RELEASE_BETA_2026_09_26.md`. **What is left: Phase 88** (every major
language), and the in-game checks of 84 and 86.

**Sprites at the far LOD, 2026-09-28, fixed and committed, uncut**: a user
reported an imported Uruk-hai Crossbow drawn with the destination's old sprite
at its base armour level, the upgrades right. A sprite is named after its
model (`<faction>_<model>_sprite.spr`), so a model whose name the destination
uses brings a sprite path the destination uses too, and the relocating modes
only moved `unit_models/`: the default mode overwrote the destination's own
sprite, "keep" left the new unit wearing it. Now a differing sprite at that
path takes the source's tag (`france_Uruk_Crossbow_thir_sprite.spr`), its
sheets with it, unless the mode is "overwrite"
(`transfer._rename_colliding_sprites`; the dedup reads the rename back).
`tests/test_transfer_sprites` (14). The reporter's own mods are not installed
here, so the fix is proved on Reforged into a DaC copy with a planted sprite;
waiting on the reporter to confirm in game.

**The user's friend on mounts, 2026-09-27, confirmed in the packs**: a horse
and a camel are posed about different origins. Every horse skeleton in
vanilla, DaC and Reforged (`fs_horse`, `fs_fast_horse`, `fs_heavy_horse`, the
`_marka` ones) has its root, `bone_H_Saddle`, at 0,0,0 with the hooves 1.66
below; `fs_camel` (and `fs_camel_warg`) has `bone_camel_root` 1.515 up with
its feet at 0.1. The meshes agree (Reforged's `armor_camel` y 0 to 2.30, DaC's
`mount_barded_horse` -1.89 to 0.74). In play both stand on the ground, because
a horse's animations lift its root by about 1.6 (`fs_horse_stand_a_idle`,
root at y 1.595 on frame 0). The two share no bone name, so 86's carry by bone
name moved nothing and would have written a camel that stands still: it is
now refused (`animslot.onto`), and a carry whose root does share a name but
rests at another height says how far the unit will stand above or below the
ground (`animslot.root_shift`). `test_animslot` 5b (4). **ROCSS is no longer
installed** (only DaC and Reforged), so `test_animslot` and the other ROCSS
suites skip; 5b was run on its own.

**Phase 86 is done - animations on their own, 2026-09-26, and with it all the
animation work (77-86).** On the user's word ("finish up all animation work
and then release it this time to 2.4"). `unittransfer/animslot.py`: the
animation editor opens on a packed action in any mod with packs of its own and
**saves the edit into the pack**, appended under
`animations/edited/<skeleton>/<name>.cas` with the skeleton's entry rewritten
to point its slot there (`animpack.replace_entry`; appending the skeleton again
would lose to the first copy, 82's question 5); **Use it here** puts another
mod's take on a slot into this one, its bytes as they are when the bones match,
carried across by bone name when not; **Bring a skeleton from another mod…**
ports one skeleton with its animations, renamed `<name>_<source>` when the
name is taken, optionally pointing the model on screen at it. All three keep
the mod rebuildable (a loose file and `descr_skeleton.txt`'s line) and are one
Undo each. The port now picks a slot's entry by path and scale. The editor's
loose save says a loose file does not override the pack. `test_animslot` (50).
**In-game checks pending**: an edit saved in the editor playing in a battle,
and a model on a renamed skeleton animating. 82's write-up is in
`ROADMAP_ARCHIVE.md` with 86's. Full suite: 20 of 163 red, the 18 of before
(the installed mods' own data) plus `test_packport`, whose re-measured figure
moved with the port's choice by scale (10 979 slot paths reused, from 11 133;
updated), and `test_factionaudit`'s time limit under six suites at once (66/66
alone).

**82's question 2 answered in game, 2026-09-26: the `.dat` header's count
matters.** With both `.dat` headers set back to Reforged's pre-port counts and
the `.idx` files whole (`phase82_kit.py apply2`), the game logged "Missing
skeleton for secondary weapon" for 44 of Reforged's own units (their weapon
skeletons early in the pack, inside the count) and crashed when the Balrog was
picked. Each `.dat` header must equal its `.idx`, as 81's writer keeps it. Kit
undone, byte for byte. **82 is answered but for a renamed skeleton**, which no
transfer produces; carried into 86. The user's friend, 2026-09-26: the game
rebuilds only when the packs are removed; a skeleton pair can differ in case
alone (vanilla's `MTW2_Halberd_Primary` / `_primary`), now looked up exact-case
first (`5bd1f65f`).

**Phase 85 is done - pack housekeeping, 2026-09-26, committed and uncut.**
`unittransfer/packhouse.py`: per mod, what its packs hold that nothing plays
(a path again at a scale it already has, a copy at a scale no skeleton has, a
path no slot names, a skeleton name twice), and a compaction that writes the
packs again holding only what is played, the old four kept whole in the mod's
`.ut_compacted/<id>/` until Undo or "Forget the old packs" in the log. On the
Home screen, each mod card's **Animation packs** line. The rule under it: an
animation is its path **and** its scale, a slot plays the copy at its
skeleton's scale, else the smallest rescaled (`animpack.resolve_slot`).
**Measured: all three installs are clean.** DaC's 808 and Reforged's 102 paths
listed more than once are each at a scale of their own, all played, every later
copy an exact rescale of the first (this corrects the morning's note under 82
that Reforged's were dead bytes). Found on the way: 81's port picks a slot's
entry by path alone; on screen it plays the same because of those exact
rescales (the Balrog and Stewards Guards measured), and 86 makes it choose by
scale. `test_packhouse` (19): a copy of ROCSS given one of each kind of waste
compacts back to ROCSS's own four files byte for byte, and undoes.
Full suite after both: 18 of 162 red, all in the campaign, map, effects and
recruitment suites on the installed mods; the ones that could touch a transfer
(effects, health, codeview, recruitment, edusort) fail the same on `3fe86b8c`.

**Phase 84 is done - a ported unit kept rebuildable, 2026-09-26, committed and
uncut; the in-game check waits.** On the user's word ("continue next 2
phases"). `unittransfer/animloose.py`: for each skeleton a port adds, a loose
`.cas` per animation it plays (where none is found), an `.evt` per distinct
set of cues, and a `type` block at the end of `descr_skeleton.txt` rendered
from the packed skeleton, its combat settings from the source's own block.
`TransferOptions.keep_rebuildable`, on by default, with a second switch in the
composer; one undo takes it all. The `Version` line is never touched, so it
never starts a rebuild. Proved without the game: `to_packed` packs a `.cas`
the way the engine does, and every ROCSS animation and every tenth DaC
skeleton's round-trip to their entry (one DaC entry, `Knife_Default`, is
built at another scale than it says and cannot); every slot of both mods
round-trips as flags. The working model of a rebuild (written under 82's
questions 2 and 4): only when neither the mod's packs nor vanilla's load,
and one missing file fails the whole rebuild; no installed mod can rebuild, so
84's done-when needs a kit mod that can. `test_animloose` (19).

**82, questions 5 and 6 answered in game, 2026-09-26.** `dev/checks/phase82_kit.py`
put two kits on Steward's Guard in Reforged (four pack files backed up whole):
a second `pack.idx` entry for its standing idle holding `die_forward_2`, and a
loose `.cas` at its walk's path holding `celebrate_1`. The user: "they idle and
walk normally". So **the first of two duplicates plays**, and **a loose `.cas`
does not override a packed path**, even with Reforged's `[io] file_first = true`.
The game's log (`logs/trace.log.txt` in the game folder, rewritten each launch)
has nothing about either; `pack.dat` was untouched, so no rebuild either. Kit
undone, all four files byte for byte. Consequences written into 82, 85 and 86 in
`ROADMAP.md`: 86 saves an edit under a new path and repoints the slot; 85 keeps
the first copy. Left in 82: question 2 and what triggers a rebuild.

**The 687 slots all named, 2026-09-26.** A list of the engine's slot names in order,
shared by the user's friend (`dev/reference/m2_slot_names.json`), agrees with every
slot measured off the packs, now 462 with Reforged installed again (455 before), so
`skeleton_slots.json` takes the rest from it and it settles the ten groups (91 is
`die_to_back_right_2`, 93 `die_to_back_left_2`, 655 `crew_right`...). The builder
measures first and stops if the two ever disagree; the table records which slots
were measured (`skelslots.measured`). `test_skelslots` (22).

**82, question 1, answered in game on 2026-09-26: yes.** The user: "it works,
hobbits animate fine". Reforged loaded a `pack.dat` and `skeletons.dat` with
entries appended and both headers' counts updated, and played the appended
animations. Then, on the user's word ("transfer eur chariot, eur troll and eur
balrog"), three more into Reforged: **Suriut Chariots** (the chariot's
`fs_chariot_eur` brought, mount block added; Rhun and Umbar), **Trolls**
(`EUR_Troll_Slow_Mace`; Orcs of the Misty Mountains, Isengard, Rhudaur) and
**Moria Balrog** (`balrog` brought, mount and mounted engine added; Orcs of the
Misty Mountains, Rhudaur). The Balrog's engine fires `fireball_engine_set`,
which only DaC's effect files declare: a transfer now comments out a
`shot_pfx_*` line naming a set the destination lacks and says so (Reforged is
not M2EX, so effect sets are not ported). Ids `20260926-082147-ba7df6`,
`-082149-9e34e4`, and the Balrog's `-082151-d281b7`, which the game then refused:
"Invalid number of soldiers 120". DaC's M2TWEOP lifts the M2TW guide's 100 (twenty
DaC units have 120); ROCSS and Reforged top out at exactly 100. A transfer now
holds the soldier count to 100 unless the destination's own units already pass it,
and says so; every other Phase 39 ceiling (`educeil`) on the composed block is
reported. The Balrog was undone and done again as `-082721-0e5e1e` with 100 men.
`pack.dat` measured at 226 609 180 bytes. Reforged's packs: 10 208 animations, 374
skeletons, every check passing. **All four play in game** (the user: "it works!"), and after the session Reforged's four pack files were exactly as written (08:27:21, `pack.dat` 226 609 180 bytes): no rebuild with `descr_skeleton.txt` left alone. For 82's question 3, **Stewards Guards** into Reforged (`20260926-093750-178386`): its
`MTW2_Mace_no_stun` names DaC's copies of the `MTW2_Mace` paths, which Reforged holds with
its own bytes, so 174 of its 175 slots point at `ported/divi/...` paths no file on disk has;
Reforged's own `MTW2_Mace` (187 paths) untouched; `pack.dat` 230 372 897 bytes. **It plays** (the user:
"Yes it works"), so a path that exists only inside the pack works. (A renamed skeleton cannot arise through a transfer: only a name the pack lacks is
brought.) Still open in 82: when a rebuild happens, which duplicate wins, and whether a loose `.cas` overrides a packed one.
`test_animtransfer` (29).

**Phase 83 is done - Unit Transfer brings a unit's animations, 2026-09-26,
committed; the in-game check is with the user.** On the user's word
("continue but transfer a unit with a skeleton that doesnt exist from eur to
reforged"). `TransferOptions.bring_animations` (on by default) ports every
body and weapon skeleton a copied model names that the destination's pack
lacks, with Phase 81's engine, renames them in the copied entries when taken,
does the append first and refuses before writing anything, and folds the
appends into the transfer's one undo. `descr_skeleton.txt` is deliberately left
alone until 84 (a rebuild from it could drop pack-only animations).
**Done for real**: DaC EUR's Hobbit Infantry (`EUR_Hobbit_Spear`) into the
installed Third_Age_Reforged as `Hobbit Infantry (copy)`, shown as
Hobbitry-in-Arms, owned by Gondor and Cardolan there; 4.18 MB appended, every
check on Reforged's packs passing, all 182 slots playing in the viewer.
First try, `20260926-080427-fac6e3`: the game refused Reforged's whole EDU on "Invalid ownership type 'united'", a DaC faction Reforged has not got, which the transfer had always copied as it was. Fixed (`_drop_unknown_factions`: a faction the destination's descr_sm_factions.txt lacks is left out of `ownership` and the `era` lines, and the plan says so), that transfer undone on Reforged itself (all four packs back byte for byte) and done again as `20260926-081249-680f4d`; `pack.dat` again 222 165 745 bytes.
**82 is the user's**: does the game load it, do the hobbits animate, do
Reforged's own units still animate, and is `pack.dat` still that size after
quitting (if not, the game rebuilt the packs). `test_animtransfer` (24).

**Phase 81 is done - append to a pack, and take it back, 2026-09-26,
committed and uncut.** `animpack.plan_port` says what bringing skeletons and
every animation their slots name from one mod into another would do (reused
by path, by content, shared, appended, appended renamed under
`ported/<tag>/`; a skeleton reused, reused under another name, added, or
renamed `<name>_<tag>`); `apply_port` appends to the two `.dat` files and
swaps in new `.idx` files; `port` logs it with a new manifest kind,
`appended`, and `transfer.undo` truncates each `.dat` back, refusing when the
game or another tool has written it since. A real DaC `MTW2_2HSwordsman`
into a copy of ROCSS appends 1.60 MB, passes every structural check and undoes
byte for byte. The dry run of all 410 DaC skeletons matches the 2026-09-23
table but one figure, re-measured 11 133 (not 9 736). No UI: 83 is the
screen. `test_packport` (38). Full suite: 36 of 159 red, the installed mods' 36 (each checked against `6a71c0b1` where it runs); `test_viewer3d_http` had gone stale with 80a's route and is updated. **82 is next, and needs the user to run the
game**; 83 can be built without it, but whether a default port also writes
84's loose files waits on 82's answers.

**Phase 80b is done, and with it 80 - the unit as the game assembles it,
2026-09-26, committed and uncut**, on the user's word ("start next 2 phases":
80b and 81). The weapon skeletons now move the weapon: 1 066 of ROCSS's 1 800
soldier meshes weight their weapon to `bone_weapon01`, which only the weapon
skeleton has, and 80a carried it with the pelvis. `animview.add_weapons` hangs
each weapon skeleton's bones off the body's hand for the action's slot (or its
`default`), with a switch in the panel. A rider can be shown **on his mount**
(`animview.mounts_for`: the mounts his units ride first, from the EDU and
`descr_mount.txt`), the mount a second drawn model playing the same slot and
carrying the rider at its `rider_offset`. A strat `.cas` plays by the skeleton
its `descr_model_strat.txt` entry names (its skin now in the payload). *Beside
it* draws the same slot out of another mod to the right, and says whether it is
the same bytes. `test_animunit` (36). 81 followed.

**Phase 87 is done - the real world, whole, 2026-09-25, committed and uncut**, on
the user's word ("port over the complete feature of the real world maps that
is in mylaes tool, record this as a new phase at the end"). The rest of his
New Map Editor, split 87a-87h in `ROADMAP.md`: the world picker with a rotated
box, reference maps and OpenHistoricalMap, water and a heights adjust, land
use, land cover and Köppen, a new campaign from the real world, historic
sites, the Overpass chunks shown, the bundle. Built now, ahead of 80b, because
it was asked for directly.
**87a is done**: *Pick it on a world map…* on the Real world tab, the whole
world before any box exists, a box drawn, moved, resized and turned, typed
too, a worldwide search that fits the box round a place, and the map's shape
kept so nothing stretches. The turn is in `osmmap.Projection`, so everything
that uses the box sees it. `test_osmworld` (42), `test_osmmap` (66).
**87b is done**: the backdrop's styles (OpenStreetMap, OpenTopoMap, OSM
Humanitarian, a relief drawn from the elevation tiles, OpenHistoricalMap by
year with his era buttons), each with its servers in Settings, and the box
saved as a picture (PNG or SVG) in the map's own frame. `test_osmstyles` (27),
`test_osmmap` (70).
**87c is done**: OSM's seas, lagoons and lakes made sea as one paint stroke
(islands kept dry, the small ones left out), and a fifth Generate card that
adjusts the heights on land only. `test_osmmap` (83), `test_mapgen` (39).
**87d is done**: `mapreal.py`, ground types from OSM land use (his 47 tags)
and from ESA WorldCover (a WMS), climates from the Köppen-Geiger zones (the
published map as a file, no network; or a WMS), and one climate everywhere.
27's climate table now names vanilla's `unused1`/`unused2` slots.
`test_mapreal` (32).
**87e is done**: the new-map form's *The real world* choice (`mapnewreal.py`):
a new campaign on the ground under a box picked on the world map, a province
grown round each city picked there, islands joined, a port on each coastal
city's coast, heights, ground, climates and rivers from the generators, the
box written beside the map. It passes the validator on copies of both mods.
`mapnew.plan` was cut into shared parts (`test_mapnew` 25 unchanged).
`test_mapnewreal` (41).
**87f is done**: historic sites (`osmsites.py`), his 21 tags fetched for the
box in one query a chunk, each kept on disk, drawn in his colours, listed; from
a site, *Fort here* and *Watchtower here* through 22a's form, *New region
here*, and on the world picker *+ A city here* for 87e. `historic_features.txt`
in his format. `test_osmsites` (33).
**87g is done**: every Overpass fetch (coast, water, land use, rivers, historic)
goes through `osmmap.chunked`, which records each chunk. A chunk that fails is
recorded rather than failing the fetch, and one can be fetched again alone, its
finds merged. The Real world tab shows the chunks numbered on the map, failed
ones red, fetched again from the list or by a click on the map.
`test_osmchunks` (27). The caches moved to `osm_fetch`, so an old box is fetched
once more.
**87h is done**, and with it 87 (the user: "finish up 87"): *Export the map
bundle* on the Real world tab (`mapbundle.py`), a zip in Mylae's layout. It
holds the ten layers byte for byte as on disk, `bbox_coords.txt` with the
rotation, and `reference/` with `map_regions.txt` in his columns, the historic
sites already fetched (his text and a PNG a tag) and, if asked, a reference
picture. Only the picture can use the network. Byte-exact on both installed
mods (ROCSS 449 provinces, 232 ports; DaC 201). `test_mapbundle` (22).
80b followed it.

**Phase 80a is done - every animation a model has, in the Models viewer,
2026-09-25, committed and uncut.** `unittransfer/animview.py`: the viewer's
picker is every filled slot of each skeleton in the mod's `skeletons.dat` (or
vanilla's, for a mod with none), named by 78's table, grouped by family with a
find box, frames, seconds and metres beside each, and read straight out of
`pack.dat` with the packed skeleton's bones; a loose file at the path is
preferred. Each entry's skeleton sets (per mount type) and weapon skeletons
are listed; the slot's impact frame, events and turn limits are marked under
the scrubber; several actions play as a **sequence**, overlapped (0.2 s blend)
or end to end. A rider's action (pelvis carried by the mount) is drawn where
the model sits instead of sunk into the ground. `test_animview` (24).
80b followed: the weapon skeletons animating the weapon and shield bones,
the rider on his mount, `.cas` models, and before/after side by side.

**Phase 79 is done - transfer knows what the destination really has,
2026-09-25, committed and uncut.** A transfer holds a model's skeletons against
the destination's own `skeletons.idx` (`animpack.known_skeletons`; the modeldb
only for a mod with no pack), case-blind, and counts the **weapon skeletons**
too, reported apart with Makanyane's rule (it only shows if the mesh has weight
on the weapon bones). New Health source `skeletons`: ROCSS's own pack lacks
exactly three weapon skeletons, DaC's none. `test_transfer_skeletons` (17).
Full suite: 38 of 148 red, 37 of them red on the commit before too (the
installed mods); the 38th, `test_animedit`, passes alone (it shares the real
undo log with parallel suites). **80 is next.**

**Phase 78 is done - the 687 slots named, and `descr_skeleton.txt` held
against the packs, 2026-09-25, committed and uncut.** `data/skeleton_slots.json`
names 455 slots, every slot any installed skeleton fills, aligned from 678
skeletons whose text and pack agree in count (21 of them in groups whose names
always share a path); `dev/reference/skeleton_slots.py` rebuilds it.
`unittransfer/skelslots.py` reports a mod's text against its packs: DaC is in
step on all 410; ROCSS on 203 of 208 (five weapon skeletons name vanilla's
path where the pack holds ROCSS's copy). `casanim` now reads a path with a
space in it (vanilla's camels, DaC's witch), which it cut short before.
`test_skelslots` (22). No UI. **79 is next.**

**Phase 77 is done - the packs, read, 2026-09-25, committed and uncut.**
`unittransfer/animpack.py` reads `pack.idx`/`.dat` and `skeletons.idx`/`.dat`
straight out of the files, nothing unpacked: an index with every duplicate
kept, one animation as its arrays, one skeleton as its bones and 687 slots
with the combat tables carried as bytes, and a per-folder cache on the four
files' time and size. All 730 skeletons on vanilla, ROCSS and DaC and all six
indexes serialize back byte for byte; every structural check passes on all
three in about 2 s (`test_animpack`, 50). No UI. **78 is next.**

**Cut v2.3.9 and beta 2026-09-25, 2026-09-25, on the user's word ("start
next two phases and then subrelease it").** Everything since v2.3.8: the
unpacked-pack animations, 68, 69, 71's data-zip load, 74, 75, 76 and the strat
texture order go on both lines; 70, 71's campaign zip, 72, 73, 25, 26, 27, the
validator changes (ports on their dock, stacked resources, dense forest,
uneven crossings and Smooth) and the new-campaign header fix are the beta's.
**77 is next.**

**Phase 27 is done - the layer generators, 2026-09-24, committed.** The
Campaign Map's *Generate* tab (under Map): heights from the real world at the
engine's own scale (land only unless asked), ground types from the heights by
bands, climates from the ground types, and rivers, cliffs and volcanoes from
OpenStreetMap drawn as the engine can build them. Each is a plan with a
preview, then one Undo. The two network ones are under the Real world switch,
which is still off. The Köppen and land-cover fetchers were not built; the
archive says why. **77 is next.**

**Phase 26 is done - map resize, and a map from scratch, 2026-09-24,
committed and uncut.** The Campaign Map's *Size* tab (under Map) grows or
shrinks the map by four margins in tiles. New ground is the map's own sea, and
every coordinate the game's files hold moves with the west and south margins:
the strat, the events, the custom tiles, the battles and the campaign scripts
(DaC 7,149 in 9 files). A shrink that would leave anything standing nowhere is
refused, with file and line. *New map* makes a new campaign on an island of
provinces in its own folder, one province and a leader per faction picked,
which validates clean. The RLE writer is ten times faster, byte for byte the
same. **27 is next.**

**The validator, from a modder's feedback, 2026-09-24, committed and uncut.**
Ports are drawn on their dock (the engine's own choice of sea tile); a stacked
resource is no longer a finding (the engine loads every copy); a settlement on
dense forest is fatal; an uneven river crossing warns, with a per-crossing
*Smooth* fix.

**Phase 25 is done - the real world behind the map, 2026-09-24, committed and
uncut.** The Campaign Map's *Real world* tab (under Map) aligns a map to a
north/south/west/east box (typed, or a `bbox_coords.txt` from Mylae's New Map
Editor), draws OpenStreetMap over it, fetches the real coastline and shows in
red every land tile on its water side, makes those sea as one paint stroke, and
finds places by name: go there, start a new region from one, or paint its
boundary onto a region. **Off until Settings, Real-world map, turns it on**;
nothing has been sent to OpenStreetMap from here. **26 is next.**

**Suites no longer open browser tabs, 2026-09-24.** `UT_NO_BROWSER=1` stops
`app.py` opening one; `main/dev/checks/run_suites.bat` runs every suite hidden
and writes `suite_report.txt`.

**Phase 76 is done - a building tree from another mod, 2026-09-24,
committed and uncut.** *From another mod…* on the Buildings screen brings one
or more building lines of another installed mod across whole: the block, its
text keys (per-faction and per-culture wording carried to the mapped name) and
its building cards. Every faction and culture the destination lacks is mapped
(default: the source faction's own culture if the destination has it) or left
out; a recruit pool for a unit it lacks is left out and listed; a hidden
resource it lacks is added; a level that needs a line, resource or religion it
lacks refuses with a one-click *add that line*. A same-named line is swapped in
place under *Replace*. One backup, one Undo. Every line alone: DaC into ROCSS
91 of 136 plan, ROCSS into DaC 91 of 107. **25 is next.**

**Strat textures follow the game's order, 2026-09-24, committed and uncut.**
A `.cas` material named `x.tga` is looked for as `x.tga.dds`, then `x.tga`,
and never as `x.dds`. DaC's Amroth general (grey since Phase 75) paints, and
864 materials in the two mods that have both a real `.tga` and a `.tga.dds`
now show the `.tga.dds`, as the game does.

**Phase 75 is done - the `.cas` model view placed by its skeleton,
2026-09-24, committed and uncut.** A skinned strat model is now drawn in its
bind pose (each node's pivot chained from the root, each vertex moved by its
bone) instead of piled on the origin; all 296 characters in both mods stand,
and all 1,190 settlements and other static models are served byte for byte as
before. A model with no pivots of its own borrows a skeleton `.cas` beside it.
53 ROCSS models with a baked animation, its diplomat among them, now decode
at all. **76 is next.**

**Phase 74 is done - a settlement model imported and assigned, 2026-09-24,
committed and uncut.** *Import…* beside each level's model on the Cultures
screen (and the fort, fort wall, fishing village and watchtower lines) copies
a settlement `.cas` from another mod or from disk with the textures it names,
into a folder where nothing is written over, and puts it on that line keeping
its settlement plan. One backup, one Undo.

**Phase 73 is done - M7, a campaign imported from another mod, 2026-09-24,
committed and uncut.** *From another mod* under *New campaign* in the
campaign browser brings a campaign of another installed mod in as a new
campaign, with its map in its own folder so the base map is untouched. Each
faction is mapped onto a slot this mod declares (same slot, else a free one of
the same culture); a unit it lacks is substituted or left out, and a general
left with nobody gets his slot's bodyguard; buildings, traits, ancillaries,
resources, forts, abilities and battle models it lacks are left out and
counted; religions and rebel types are mapped; names, portraits, region names,
event text and menu keys come across. ROCSS into DaC plans in about 4 seconds.
One backup, one Undo.

**Phase 72 is done - D13, a horde start for a new faction, 2026-09-24,
committed and uncut.** The People panel's new *Horde start* tab (also on the
map's Create screen) fills a faction that holds nothing, the shape 16j-2's
*New faction* leaves. Two modes, both measured on the game's own files: *on
the map from turn one* writes a leader, an heir and more named characters,
each leading one army on free land in a chosen province (D10's grid, two
tiles apart), names from the faction's pool, and the family line; *arrives
later* is vanilla's Mongols: `dead_until_resurrected`, an `event
emergent_faction` in `descr_events.txt` with its provinces, and
`spawned_on_event` on the faction's head line. Both write the seven horde keys
and a roster when the faction has none (its own, else the first complete
horde in the file, else vanilla's). No script is written. Up to three files,
one Undo. **73 is next.**

**Phase 71 is done - D12, a campaign as a zip and any `data/` zip loaded back,
2026-09-24, committed and uncut.** The map's Export tab downloads one
campaign (the base map, the campaign folder, the region names) at its `data/`
paths with a `project.json`, leaving out `map.rwm` and the side copies (22 in
ROCSS, 84 MB of them). *My changes* loads any `data/` zip back (that one, the
changed files, a faction's files): each file planned through Phase 62's put
and shown as new, the same, replacing (records named) or refused; stale
compiled maps deleted; one Undo. **72 is next.**

**Phase 70 is done - T6, every tile as text, 2026-09-24, committed and
uncut.** The map's Export tab writes a `.tsv`, a row per tile: both
coordinates, region, settlement, owner, marker, ground, feature, climate,
height, sea, optionally each layer's colour; land only or the query's
provinces only. A whole map is about a second (ROCSS 260 100 rows, DaC
248 370), and every sampled row agrees with the tile probe. **71 is next.**

**Phase 69 is done - agents and generals, 2026-09-24, committed and uncut.** A
tab edits `descr_character.txt` (each type's actions, wage and action points;
each faction's strat models, battle model and kit), with a grid of which
faction has which type. **The join**: a strat model's card lists every
character block it stands in for, as links, and each model in the tab links
to its own card; routes can now open a Strat models card or a Models editor
entry. Both mods' models and factions all resolve; DaC has two `england`
inquisitor blocks. **70 is next.**

**Phase 68 is done - walls, gates and towers, 2026-09-24, committed and
uncut.** A tab edits `descr_walls.txt`, which is per wall level (0 to 4), not
per culture as the roadmap row said: the wall, the gateway and its gate types,
the tower's firing levels, the gatehouse. Held against the EDB: every
`wall_level` has a block, and every building's `tower_level` has enough firing
levels on its wall. Both mods clean but ROCSS's three empty `shot_gfx` lines
(notes). **69 is next.**

**Animations from an unpacked pack play, 2026-09-24, committed and uncut.**
Asked for by the user: DaC's `pack.dat` had been unpacked in place, which
keeps each file under the path it was packed from, so its 10 427 files sit
under `data/animations/mods/<nine mods>/data/animations/` and the viewer
found none of DaC's 14 735 `descr_skeleton.txt` paths. `casanim.find` now
looks where the game reads (`data/animations/...`), then at the whole path
nested under `data/animations`, then by what follows the last `data/` when
only one file matches, and never by file name alone: 10 396 + 226 found.
**The unpacked files are not `.cas`**: they are pack entries with a `.cas`
name, so `casanim.read_packed_bytes` reads them with the bones of the
unpacked skeleton (`animations/skeleton/<name>`), 40 460 of 41 501 on DaC
(the rest name a skeleton the unpack lacks). MTW2_Mace's walk out of the pack
measures what the loose file did (0.9 s, 1.62 of travel), and the .glb export
still matches Blender. An edit saves as a loose `.cas` beside the entry,
never over it. **68 is next.**

**Cut v2.3.8 and beta 2026-09-23, 2026-09-23, on the user's word
("subrelease it").** Everything since v2.3.7: 55b, 56 to 67, the routes and
trail, the campaign-constants wording, the texture-import fix and the
effect-set fix. Settlements (61), the people panel's ability picker and the
side-panel typing fix are the beta's alone. **68 is next.**

**Phases 77-86 added 2026-09-23, after 25-27**: animations that travel with a
unit, appended to the destination's packs with no unpack or repack. Plan,
measurements and the Discord facts are under *Phases 77-86* in `ROADMAP.md`.

**Effect sets read from every file the engine loads, 2026-09-23, committed and
uncut.** The follow-up Phase 67 found. The effect index and the placeholder
rule read the files `descr_effects.txt` lists (18 on both mods, plus
`descr_oil_effect.txt`, which the executable loads by name) instead of four
fixed ones: ROCSS goes from 112 sets to 344, DaC from 118 to 218, and a
transfer stops blanking the 165 ROCSS projectile lines that point at sets DaC
has outside the four. A listed file the mod does not ship is read from the
install's `data` folder when it is there; when it is packed (this install),
a name nothing can check is still blanked, and the plan says so apart. An M2EX
import never creates an effect file the destination leaves to the base game,
since a mod's copy replaces the base game's whole file. Write-up under Phase
67 in `ROADMAP_ARCHIVE.md`.

**Phase 67 is done - area effects, 2026-09-23, committed and uncut.** A tab
edits `descr_area_effects.xml`, which is battle effects (sickness, fire,
explosions, split shots, holy auras, sets of them), not the interdict the
roadmap row said. The one warning on each mod is a projectile naming an area
effect never declared: ROCSS's `ae_fearcommand_arrow`, DaC's
`ae_poison_javelin`. Found that the effect-set index reads 4 of the 18 files
`descr_effects.txt` lists, which blanks real projectile effects on transfer;
fixed the same day (below). **68 is next.**

**Phase 66 is done - hero abilities, 2026-09-23, committed and uncut.** A tab
edits `descr_hero_abilities.xml` over a new shared reader (`leafxml.py`, also
67's), and the people panel's Hero ability picker now offers what the file
declares, warns on a name it lacks, and links to the ability. Every ability a
character names in either mod is declared; ROCSS's Heart of the Lion has its
selected sprite twice. **67 is next.**

**Phase 65 is done - battle banners, 2026-09-23, committed and uncut.** A tab
edits `descr_banners_new.xml`, the faction audit has its Battle banners row,
and the faction clone writes its thirteenth file. Found DaC's thirteen lines
after `</Banners>` and ROCSS's two broken texture paths. **66 is next.**

**Phase 64 is done - animals, standards and advice, 2026-09-23, committed and
uncut.** One tab, three files: `descr_animals.txt` (checked against the EDU's
`animal` lines and the battle modeldb), `descr_standards.txt` (the flag models,
six rectangles, the symbol sheets) and `export_descr_advice.txt` (threads,
items, and the triggers that fire them). Found ROCSS's Princess carrying
`animal wardogs` where the file declares `wardog`. **65 is next.**

**Phase 63 is done - populace and off-map models, 2026-09-23, committed and
uncut.** A tab edits `descr_lbc_db.txt` (each faction's townsfolk, shares
totalled to 100) and `descr_offmap_models.txt` (navy, settlement and port, read
as the brace tree they are). It found DaC's `faction egypt` with no opening
brace, which ends DaC's navy section fourteen factions early. **64 is next.**

**Phase 62 is done - B3, one file in or out, 2026-09-23, committed and
uncut.** Raw text downloads the open file, replaces it from disk, or puts any
file at any path under `data/`, each a plan (encoding changes, the file's own
reader, `.strings.bin`, a DDS wrapped onto a `.texture`) and one Undo. **63
is next.**

**Phase 61 is done - B2, settlements deleted, created and copied, 2026-09-23,
committed and uncut.** The settlement panel deletes a settlement (the
province stays, as vanilla's Durazzo does; a moving capital and a faction left
with nothing are said), creates a village in a province nobody holds, and
copies a settlement into the same province of another mod's campaign,
leaving out and naming buildings that mod lacks. **62 is next.**

**Phase 60 is done - add a religion, 2026-09-23, committed and uncut.**
Adding a religion now also gives every region's `religions` line `name 0`
in every `descr_regions.txt`, can start it with a share in chosen regions
(taken from the others in proportion so each line stays exactly 100), gives
the share back on a delete, and can copy another religion's pip. **61 is
next.**

**Phase 59 is done - settlement mechanics, 2026-09-23, committed and
uncut.** A tab beside Campaign constants edits
`descr_settlement_mechanics.xml`: the growth, order and income factors
(`SIF_MINING` is the mines) and the two population ladders. DaC's
`large_city` upgrading below its own base is why "upgrade above base" is not
a rule; an upgrade above `max` is. Both mods clean. **60 is next.**

**Phase 58 is done - will this mod even launch, 2026-09-23, committed and
uncut.** Each Home card has a *Launch* row: every way the mod folder offers to
start the game (a `.bat`, the M2TWEOP launcher's `uiCfg.json`, a bare `.cfg`)
and, for each, whether its `.cfg` names this folder, sets `file_first`, and
starts an executable that is there and Large Address Aware. Both installed
mods will start. **59 is next.**

**Phase 57 is done - edit an animation, and get a model out, 2026-09-23,
committed and uncut.** The Models viewer's Animation section has an *Edit*
fold (trim, speed, in place, scale, turn a bone, set a bone at a key) over a
writer that puts all 1 751 loose files back byte for byte, and saves beside
the original with an optional `descr_skeleton.txt` repoint and one Undo; every
save says a loose file reaches the game only once `pack.dat` is rebuilt
(`xidx`). *Export* gives a `.glb` (skeleton, skin, texture, actions; stock
Blender imports it and its posed man matches the viewer's within 0.4 mm), an
`.obj` zip, and `.texture`/`.dds` conversion. **58 is next.**

**Phase 56 is done - several factions at once, and the faction files as a zip,
2026-09-23, committed and uncut.** The first of the phases scheduled when the
user asked for the rest of the roadmap (56-73, then 25-27). *Add a faction*
takes several rows from one donor, planned one on top of the other and written
as one job with one Undo; each row can set its titles and strengths, and a
checkbox turns the donor's name in its copied text into the new one ("Mordor
Scout" to "Rhûn Scout"). *⇩ Faction files* downloads every faction file, and
the open faction's art, as a zip laid out under `data/`. **57 is next.**

**Phase 55b is done - a battle model that moves, 2026-09-23, committed and
uncut.** The viewer's new *Animation* section lists every action the entry's
skeletons name, plays the ones the mod ships loose (DaC's MTW2_Mace: 156 of
195) and marks the rest packed (ROCSS: all of them, and it says so). Play,
pause, scrub, speed; a cycle is played in place. **It found a defect in 55a**:
an animated file's pivots come after its key block, not before, and both
orders fit every byte count, so 55a's checks passed while every key was read
`nodes x 12` bytes late. Read right, w is last and every rotation is unit
length; 55a's "the exporter does not normalise" was the misread too. The skin
is two bones a vertex, packed like the normals (first bone in the third
byte), done on the CPU at 1.7 ms a frame. Not done: `pack.dat`, the
skeleton's `scale`, a rider on his mount. Write-up under *Phase 55*.

**Routes, tabs and a breadcrumb trail, 2026-09-23, committed and uncut.**
Asked for after a Health run: open the file behind a finding in a NEW tab, and
get back to the list where you left it. A screen and the record in it are now
one object, a **route** - `{mode, name, tab, rel, line, key}`, which is the
shape `health.py` already hung on every finding as `open`. It has an address
(`?go=<mode>&name=…`, the general case of the hand-rolled `?edit=` and
`?building=`), so a link to one is a real `<a href>` and **middle click opens
it in a new tab without a line of JavaScript** - only the plain left button is
intercepted, so ctrl-click and the context menu come free. Under the header,
the **trail**: where you have been, as links, with ← →. It is a list with a
finger rather than a stack, which is what makes Forward exist, and each entry
keeps the screen's scroll, so fixing a finding and coming back puts the row you
opened it from under the cursor. `hlOpen`'s walk moved into `navGo` in core.js,
`state.modeTrail` became `state.trail`, and the browser's Back button walks the
new one. Two things it found: **Health crashed when a repaint reached it before
its report did**, which is what a tab opened straight on `?go=health` does, and
**a dialog survived a mode switch** and sat over the screen that came next -
the crumb bar is under it, so both are fixed. `test_back_button` covers the
trail, the address and the shutting.

**Campaign constants: two findings that were not what they said, 2026-09-23.**
Reported off a Health run. `bool="true "` was called "not true or false", which
is no help in front of a box that reads true: blank space inside the quotes is
now named as blank space, as a warning, with the trimmed value in the sentence.
And `int="100.0"` was called "not a whole number" when it is a hundred: a whole
number spelled as a decimal is taken, as a **note**, so it is out of Health's
default list; `100.5` in the same box is still an error. `cdbBad` in the UI was
taught the same two, so the box no longer paints red for what the server takes.
A campdb finding also carries its `key` now, so Health's Open → lands on the
tag instead of the top of the screen.

**A tester's pass on the building editor, 2026-09-22, committed and uncut.**
Eight reports, two of them real defects. **Hiding the code view dropped its
text** while the rows still counted lines from it, so Probe and Save planned
those numbers against the whole EDB: "capability line 8 is no longer there -
skipped" for every row, and the edits to them were lost (the pane is now kept,
only hidden). **Resource names were matched by spelling**: the vocab keyed each
hidden resource as the region file wrote it, so an EDB declaring `Resl` found no
region carrying `ResL`. The rest: a faction picked brings its culture, the grid
card's buttons wrap, the resource picker is a suggestion list instead of a
`<datalist>` (Chrome hid the exact match and matched region names), an
**Interface size** setting (CSS `zoom`, every vh/vw divided back by it), and the
editor's scrolling lists and Probe fold to their headings, closed by default.

**Phase 44 is done - the EDB's tree, checked, closed 2026-09-20, BOTH lines.**
Nine rules ship, **three are refused, and the refusals are the phase.** The
scoping said six go in as stated; measuring found that **one of the six could
not either**. His "a level nothing upgrades into is unreachable" assumes every
line is a chain, and **42 lines across the two installed mods are not** - their
levels are alternatives picked by a hidden resource, so "reachable" means
nothing on them. Reshaped to `tree.second_entry` at `note`, excluding those,
which leaves three real multi-entry chains on DaC, and DaC ships.

The two level-count ceilings are refused on Phase 12's ruling, **a count from a
wiki is not a fact about a mod**: his "vanilla limit is 9" fires on two DaC
lines at 13 and 12 levels and that mod plays, and his "approaching 50" has
nothing to measure against. Both are in `buildings.RULES_REFUSED` and travel
out to the panel, because the next person to read his validator will find them
in it.

**The five reference rules find nothing on either mod, which is what they are
for** (Phase 31's precedent). The reassuring number is **336
`building_present_min_level` references, all resolving both the line and the
level** - the one condition in the EDB that can dangle twice and had nothing
checking it. Write-up under *Phase 44* in `ROADMAP.md`. **45 leads.**

**Phase 51 is done - order, insert below, a still code view and every gate at
once, closed 2026-09-21, both lines, cut as v2.3.6 and beta 2026-09-21.** Recruit pools and
capabilities drag and step, and the file gets the list's order; `＋` puts rows
under the one it was pressed on; the code view scrolls on click only (a
setting); and each clause says which regions pass all its resource gates.
**It found a shipped defect: trade resources were never in any region**, so the
clause picker has said "nowhere" for every `requires resource` since Phase 12.
They are placed by `descr_strat.txt`, and `edbvocab` now joins them in. With
that fixed, three real DaC pools can be met nowhere, and now say so.
Write-up under *Phase 51* in `ROADMAP.md`.

**Phase 52 is done - change sets, closed 2026-09-21, both lines, committed and
uncut.** A **My changes** screen: every save to a mod is recorded as it happens
(the original on first touch, yours on every write, both outside the mod), the
change list is worked out record by record, and a port onto the mod after an
update, or onto another folder, is a three-way merge per record with a
checklist, a side-by-side and one Undo. Export and import as one file. The hook
is `logutil.file_op`, the one function every writer passes. Undoing a port puts
the set back as well as the files. Write-up under *Phase 52* in `ROADMAP.md`.

**Phase 53 is done - change sets switched in place, closed 2026-09-21, both
lines, committed and uncut.** *Versions of this mod* on My changes: several sets
per mod, one on, and a switch that takes one set's records out and puts
another's in as one job with one Undo. Off is the port run backwards against
the disk, not the baseline written back, so an update is never thrown away with
your edits; a switch that would conflict is refused and names the records. With
every set off, the next save starts a new version. Write-up under *Phase 53*.

**Phase 45 is done - the hidden resources line, closed 2026-09-21, both lines,
committed and uncut.** A panel on the Buildings screen adds names to the EDB's
`hidden_resources` line and takes them off; a removal first lists every
province that carries the name and every clause line that gates on it (on DaC,
`Eregion` is 10 provinces and 636 lines) and is refused until that is
acknowledged. The count is stated beside TWCenter's 63-or-64 ceiling, which DaC
(75) and ROCSS (74) both pass. Write-up under *Phase 45*.

**Phase 46 is done - Cultures gets a screen, closed 2026-09-21, both lines,
committed and uncut.** Cultures is its own mode with a four-tab form, the port
ladder is editable at last, **Duplicate** writes a new culture from one that
works and names the text keys, factions and art it still needs, and the Factions
form is on five tabs. The scoping's "three EMT_<CULTURE>_PRIEST keys" was wrong:
a culture has one to five, and the common ones are per faction. Write-up under
*Phase 46*.

**Phase 47a is done - the six export sound banks, closed 2026-09-21, both
lines, committed and uncut.** A **Sound banks** screen beside Unit Sounds opens
soldier voices, strat map voices, battle events, pre-battle speech, advice and
narration: each a tree of blocks, each block's events editable, and any block
duplicated, renamed or removed. It is a new parser, not `sounds.py`: those files
set depth by keyword rather than indent, carry `VnV` as a line of its own, and
put attributes on sample lines. All twelve files on both mods round-trip byte
for byte. Write-up under *47a*.

**Phase 47b is done - the sound scripts, closed 2026-09-21, both lines,
committed and uncut.** A **Sound scripts** tab beside the banks opens the 31
`descr_sounds_*.txt` files and music types: every event, `DEFAULT:` line and
setting editable, a selector's values changed in place, a named event copied,
renamed or removed. Attributes are typed off what the two mods write. All 64
files round-trip byte for byte. A selector's block is never cut, because its
extent is set by indentation these files do not keep to. Write-up under *47b*.

**Phase 48 is done - the strings screen adds and removes, closed 2026-09-21,
both lines, committed and uncut.** A tagged archive takes new entries and loses
rows in the same save as its edits, with the count before and after shown; an
archive addressed by position says why it takes neither, in the backend's own
sentences. A new tag with a space or a brace is refused (none of the 36,219
installed tags has either). Write-up under *Phase 48*.

**The 2026-09-13 pass is finished, and so is everything scheduled.** Phases 45,
46, 47a, 47b and 48 are all committed and uncut, each a subrelease on both
lines; what comes next is the user's call. Write-ups under *Phases 51-53*
in `ROADMAP.md`.
**This repo takes outside contributions now, in two shapes.** **Demircan
pushes directly to `origin/master`** - `865c22f`, "campaign map editor v0.1",
2026-09-20. **Check `origin` and pull before starting any work**: the two port
commits were sitting unpushed on top of his and had to be rebased.
**WalhallaZ contributes by pull request** - `4ca984e` is
`Medieval2-GUI-Toolkit#1`, ported rather than merged, and he is credited by
name in v2.3.5's notes. Two different habits, and only the first one can
surprise a session mid-edit.

**Nothing of ours was overwritten by it.** His commit branched from `4ca984e`,
before both port commits, and touches `unittransfer/server.py` only inside the
campaign-paint handler. It never goes near `app.py`, `unittransfer/startup.py`
or `dev/release/build_release.py`, which is where the port work is. The rebase
was clean and `WSAEACCES = 10013` and the move-rather-than-refuse preflight are
both still in the tree.

**His commit closes no open roadmap item.** It extends seven that are already
done - 17d's markers, 17e's hover, 20b's find box, 20c's labels and pin,
22a/22b's placement, and 28a/28b/49/50's workspace - and adds one thing that
was never tracked at all, **character editing on the campaign map**. The
searchable region browser is **not** M10 arriving: M10 is an OSM backdrop and
a region search together, three stars, and it is `Phase 25` in the Future list.
Write-up in `ROADMAP.md` under *The contributor's campaign map editor*.

**M18 is done - the map in 3D, closed 2026-09-20, asked for outright.** A
**mode** on the campaign map, not a second screen: `⛰ 3D` on the toolbar or
`D`, and the mesh is textured with `cmapPaint`'s own stack, so it has no layer,
opacity, season or colouring controls of its own and cannot drift from the flat
map. One vertex per tile with no decimation (248,370 on DaC), sea by
`mapvocab.is_sea_height` alone where his rule is two, and the ground is 23a's
composite blitted rather than sampled per tile in the browser. Two faults found
while testing it and both now in the suite: a bare `requestAnimationFrame`
hangs the build in a hidden tab, and `loseContext()` does not free a canvas to
be drawn on again. `tests/test_map3d.py`, 34 checks, the mesh run for real in
node against both installed maps. Write-up under *M18* in `ROADMAP.md`.

**Phases 44 to 48 are still what is next by the order**, and none of them is
campaign-map work, so neither the contributor's commit nor M18 moved the queue.

**Cut 2026-09-17 on request: v2.3.4 and beta 2026-09-17.**
The user asked mid-session for two more things on the mercenary panel, both in
these builds: each unit's card on every line and list row, and picking a
mercenary lights every province selling it at once, with a toggle beside the ◉
button, on by default.

**Both blocks the user set are finished.** Phase 39 closed the mercenary block
on 2026-09-17, after 32a, 32b and 32c the same day and 38 before them. Next by
the order is Phases 44 to 48, which have their own table in `ROADMAP.md`. 38
and 39 are subreleases (both lines); 32a to 32c are beta only. All of that is
cut - it is in v2.3.4 and beta 2026-09-17.

**Phase 39 is done - the engine ceilings, closed 2026-09-17, BOTH lines,
committed and uncut.** **The scoped list was Rome: Total War's**: its "max 60
men" flagged 300 DaC units and 113 Reforged units on mods that play. What is
checked now has a Medieval II source each (the archive's M2TW EDU guide and
Docudemons 5.3): 500 units (M2EX lifts it), 4 to 100 men, attack 63, HP 15,
three officers, three mount effects, two formations and how they pair. Rome's
charge/armour/shield/turns/per-faction numbers are not checked, and neither is
the 20,000-face strat limit - DaC ships three models at 30,252. Shown on the
unit editor's fields tab and as a save warning for a ceiling the edit crosses;
never refused. DaC 29 of 924 units, Reforged 6 of 427. Write-up under *Phase
39 / Done* in `ROADMAP.md`.

**Phase 32c is done - six mercenary rules and the two-pools repair, closed
2026-09-17, beta line, committed and uncut.** 39 is next and last in the block.

All six are warnings: Fellowship 49 unit lines not in the EDU and
`Mt-Gram_Province` in two pools, Reforged imperial 2 years outside the
campaign, DaC 4 events nothing in its campaign folder sets. The repair is a
**Keep in X** button per pool on the Mercenaries panel, through `region_move`,
because which pool is a choice. Write-up under *32c done* in `ROADMAP.md`.

**Phase 32b is done - who can hire what, and where, closed 2026-09-17, beta
line, committed and uncut.** The user asked for the whole mercenary block, so
32c and 39 follow straight on.

`mercpools.hire_view` resolves five gates per unit line for a faction or for
nobody, with `unknown` for an event nothing in the campaign sets. The Province
tab's **Mercenaries** sub-tab shows both directions and edits a pool entry
through 32a's writer; three new colourings (`merc_count`, `merc_any`,
`merc:<unit>`). **Reforged's imperial campaign has two lines no faction ever
hires** (`start_year 2986`, campaign ends 2984); DaC's two "dead" units are in
its EDU now. Write-up under *32b done* in `ROADMAP.md`.

**Phase 32a is done - `descr_mercenaries.txt` has one reader and it keeps the
whole line, closed 2026-09-17, beta line, committed and uncut.** 32b leads.

`mercpools.py` reads every gate - `exp`, `cost`, `replenish lo - hi`, `max`,
`initial` and the optionals - and writes by splicing at character positions.
`mapquery.parse_mercenaries` and G3's `campfiles` names are calls into it, and
every campaign reads the same pools as before. 363 unit lines on this machine,
none with a fault; the scoping's counts held exactly.

**Read before 32b: the gates are five, not four.** `factions { }` is an
optional the file's header never mentions and **41 of Fellowship's 51 lines
carry it**, so on that campaign a faction can be named outright rather than
reached through its religion. No screen in this phase, by the write-up's own
split. Write-up under *32a done* in `ROADMAP.md`.

**Phase 38 is done - `descr_campaign_db.xml` is a tab of Minor Files, closed
2026-09-17, BOTH lines, committed and uncut.** It was 16th in the order and the
last of block one, so **the campaign map block is finished and 32a leads**.

**The file types itself**, so the form needed no vocabulary: each value is one
attribute named `uint`, `int`, `float`, `bool` or `string`, and the box comes
off that. Divide and Conquer is 262 tags, Reforged 217, the same 18 sections,
and 25 tags in the first and not the second. **ElementTree is the gate, not
the parser** - a save is a splice between two quotes and a result it cannot
parse is refused; both real files round-trip byte for byte with no findings.

**Fourteen tags have words under them and they are the archive's**: the three
fort switches, the Britannia piety mode and its three values, the seven ransom
chances. Seven of them are printed whole, and those are the only ones that can
be added to a file that lacks them - **Reforged lacks all four piety tags**.
The fort permanence 22a could not reach is `destroy_empty_forts false`, and
both mods already have it. There is **no vanilla copy on this machine**.

One defect beside it, found by reading: a mod switch inside Guilds did not
clear `state.gu`. Write-up under *Phase 38* in `ROADMAP.md`.

**The upstream review of 2026-09-17 is done and nothing is scheduled off it.**
`187d9ed..439aa9b`, 34 commits, 49 files, the largest sync since the mirror was
set up; the manifest is at 342 files with none untriaged. **Four candidates are
filed as M18 to M21 in `REFERENCE_GAPS.md` and none of them is rated** - the
next action on this is the user's stars, not code. The write-up is in
`ROADMAP.md` under *The 2026-09-17 pass*.

**His `.cas` and `.mesh` readers are ours.** `m2CasCodec.js` and
`m2MeshCodec.js` carry our constant names, our values and one of our comments
verbatim, dated two days after Phase 29; the header of the reader he deleted to
make room says his own spec was invented. Those four files are `skip` now and
the asset half of the port-concept set is closed. Nothing to do about it - the
traffic has gone the other way all year - but do not audit his model code for
format knowledge again.

**Phase 50 is done - the map opens the way it is used, and the stack comes off
the column, closed 2026-09-16, beta line, committed and uncut.** Asked for as
two requests, both of them about what the screen is like before you have touched
it.

**Four switches were defaults from the first day nobody had changed since.**
The settlement names and the terrain textures both opened OFF, which is right
for a reading that costs something and wrong for the two that are how this map
is read - the first thing done on opening was turning both on, every session, on
every mod. They open ON now, in summer, with a gap drawn **neutral** rather than
pink; the tooltip already did. Each one is `saved.x === undefined` and not
`!!saved.x`, so **turning one off is still a habit that sticks** - the new
default is what a mod with nothing saved gets, not a switch that flips back
every session.

**A named view is untouched by all four**, because `mapviews.js` carries its own
fallbacks (`!!p.terrain`, `'magenta'`) and a preset saved before 23a still looks
like it did when it was saved. That separation was already there and this is the
first thing that needed it.

**The server's `GAP_DEFAULT` stays pink**, and that is the interesting half: the
browser's opening habit and "what a request that names no gap is drawn with" are
two different questions, and six checks in `test_mapterrain` are about the
second one. The browser sends `&gap=` on every fetch, so nothing but an API
caller sees the difference.

**20a's ruling finally cost more than it was worth in the column.** The layer
stack is not a tab and still is not one, but it was pinned under the tab body at
45% of the column's height on every errand and it **vanished with the column**
when that was collapsed. It is a button at the foot of the map now - `▤ Layers
2/10`, the count so a shut panel is not a hidden one - and a panel over the art
it is about. Same markup, same `#cmLayers`, so `cmapRepanel` and
`cmapWireLayers` did not move with it; `s` opens it, Escape closes it last
(after the pin and the selection), and **the ten number keys tick a layer with
it shut**, which is the ruling standing rather than being repealed. `layer_panel`
is a habit in `cmapLayerState` like the tab strip above it.

New: `cmapLayPop`, `cmapLayerCount`, `CMAP_GAP_DEF`, `#cmLayPop`, `#cmLayBtn`,
`#cmLayN` and `.cmfoot`/`.cmlaypop`/`.cmlaybtn`; `.cmside>.cmlayers` is gone.
`tests/test_web_modules.py` **105/105** (was 92). Checked live against DaC with
`map_layers` cleared: the map opens with the terrain drawn, 100 of 200
settlements named at fit, **15 tiles with no texture drawn neutral**, and the
foot reading `2/10`.

**Phase 49 is done - two strips, the colours on the left, and one place for
models, closed 2026-09-16, BOTH lines, committed and CUT as v2.3.3 and beta
2026-09-16.** Asked for directly, with a screenshot of Mylae's map screen
attached and three more requests beside it.

**28a built half the shape and this is the other half.** It grouped sixteen
panels behind six tabs and then stacked every panel of a group down one scroll,
which is the column again the moment a group has seven of them - Province did.
A tab is a group of **sub-tabs** now and one of them is showing: `CMAP_TABS` is
two levels deep, `cmapTabPanels` flattens it, and **every panel of every group
is still in the DOM with its own state**, which is the property 28a's grouping
rests on and the reason the sixteen panel modules cost nothing to move.

**Choosing a sub-tab presses that panel's own toggle.** Nine of them read
nothing until their own button is pressed, which was right stacked and wrong
behind a tab - clicking `Forts` and getting a button that says `Forts` is a
click the screen owes you. `open: {fn, at}` names the toggle and the key its
module keeps `open` on, so it is pressed once and only when the panel is shut.
**Nothing is read until the tab is chosen**, so a restored tab still opens
closed and the validator still does not run itself.

**The palette is a column on the other side of the map.** It was behind the
Paint tab, which is two clicks from the map on every stroke and took the right
column away from the region record or the validator each time. It holds the
three things a stroke needs and nothing else, it is there only while the brush
is armed, and it is wired by `cpaintWireIn` - the same function that wires the
panel and 28b's toolbar - so all three behave the same. **The layer is a toggle
rather than a `<select>`**: the one control on the screen you could not read
without opening it, and it sits on top of the colours that change with it.

**BMDB + Sprites is the Models Editor, and two things moved to make the name
true.** The Strat map tab gained the BMDB browser's own 3D panel - same split,
same saved width, same detach-and-reattach - and **206 of DaC's 237 entries**
carry a mesh the mod really ships, which is what the 🧊 is offered on; an entry
whose `.CAS` files are all in a `.pack` gets no button rather than a 404. And
**16k's model browser came here from the campaign map**, where it edited nothing
and sat beside nothing else about models. That half matters most: a settlement
is picked by level and culture out of the folder tree with nothing naming the
file, so **DaC declares 237 entries and ships 926 model files** and Amon Hen and
Minas Tirith are in none of them.

**One defect found on the way, and it was already shipped.** A docked viewer
whose host the next screen wrote over was never stopped - a WebGL context and an
animation loop drawing to an element no longer on the page. True of the BMDB
panel since it was built; a second dock is what made it worth fixing rather than
noticing. `v3DropOrphan` runs once from `applyMode`, after the render that puts
back every dock that is still real.

`tests/test_web_modules.py` **92/92** (was 86 before this phase, and 34 when
28a wrote it). **108 suites run, 96 green, and the twelve reds all fail
identically on a stashed tree**, same suites and same checks - they are the
three installed mods, not this work. `test_mapcheck` is 100/101 either way; its
other two reds in the full sweep are the one-second timing bar under load and
are not there when it runs on its own.

**Phase 37b is done - the front-end picture, framed, closed 2026-09-16, beta
line, committed and uncut.** The scoping named the frame first and was right to;
what it did not know is that there is no size `map_FE.tga` wants.

**Eight files, six distinct, four distinct sizes, three mods, and not one of
them is its own map's shape** - the closest, BCBuff's, is 3.6% out. **Two of the
eight are not maps at all** (DaC's base picture is its logo, its Shattered
Alliances one is four faction emblems) and **one of the six that are does not
fill its own frame**, because BCBuff's is a map inside a painted border.

**So the frame carries the picture's aspect, not the map's, and that is what
makes one zoom enough.** The view transform is a single scalar and stays one; a
frame shaped like the picture is exactly what lets one number draw the picture
at one image pixel per screen pixel with the map undistorted under it. **The
proposed frame is what the artists used**: registering each real picture against
its own `map_regions.tga` by the moments of the two land masks gives 1.524 px
per tile for DaC against the 1.506 proposed (**1.2% apart**) and 0.566 for
Reforged against 0.565 (**0.2%**). Only one axis of each is quotable - Reforged's
sepia painting has the same parchment for sea and land and its mask reads 98.2%
land - and **that a picture cannot be registered from its own pixels in general
is the reason the frame is proposed and then dragged**.

**The phase turned out to be a fix for a defect that was already on the
screen.** `cmapCompose` draws every layer into a canvas that is one pixel per
*tile* and the view scales that onto the stage, so DaC's 768x768 front-end
picture was being squeezed into 510x487 and scaled back up - the exact "scaling
up and then scaling down again" T3 exists to avoid, happening every frame. The
picture is out of the composite now: **100 of 100 sampled pixels reach the
canvas byte for byte identical to the file**. Lifting it out exposed a second
one, the composite's opaque backdrop painting over it, and the suite holds both
halves of that guard.

`tests/test_mapfe.py` **75/75**, new. Five suites re-run green. **Twelve suites
fail and all twelve fail identically on a stashed tree** - **a third mod is
installed now**, BCBuff, whose `map_regions.tga` is 295x189 against a
`descr_terrain.txt` saying 420x290, and the numbers moved from 37a's figures
because the mod set changed rather than because anything here did.


**Phase 37a is done - the spawn export, closed 2026-09-16, beta line, committed
and uncut.** The scoping held in full, and the distinction it rests on is why
the phase works at all: 19b refused to WRITE the campaign script because its
grammar is nothing this toolkit models, 24 kept the refusal, and reading
coordinates out of one is not writing it.

**Four fifths of what DaC's imperial campaign puts on the map was invisible on
this screen.** Its script spawns **1,324** things - 1,317 armies carrying 3,822
units - against the 305 characters `descr_strat.txt` places. Shattered Alliances
is another 1,131. The markers layer's counts now read settlement 200, character
305, fort 105, watchtower 295, resource 1,131 and **spawn 1,324**, which is why
this is the one category that opens OFF: switching it on quadruples what is
drawn.

**Every one of the 2,510 `spawn_army` blocks carries a coordinate**, so the
reading is complete rather than a sample and the export has no silent remainder.

**The reading is validated, which matters more than the feature.** Resolved
through `stratobj.Vocabulary.province_at`: **1,322 of DaC imperial's 1,324 land
in a named province and both misses are admirals**, which is correct because an
admiral is a fleet; Shattered Alliances is 1,127 of 1,131. And **all 3,822 of
DaC's unit names are in its EDU**.

**That EDU join is what found the parse bug.** A `character` line inside a spawn
is comma-separated and the `unit` line beside it is not - 4,253 unit lines over
both mods, not one with a comma. Six of DaC's carry `soldiers` as an attribute,
and stopping only at `exp` made those six "Moria Balrog soldiers 1". They were
exactly the six dead references the join reported, so **the six false findings
were the bug's own alarm**.

**Three states, not one.** A spawn that is not in a province is at sea, on a
colour no record declares (two of Shattered Alliances'), or off the map, and the
suite checks the unresolved count never exceeds the three together on every
installed campaign. **A spawn with no coordinate is not resolved at all** - a
test caught it being resolved at the `(0,0)` its fields default to, which on a
real map is ocean, so a missing field was being counted as a spawn at sea.

**Reforged's Fellowship, counted and not judged**: 45 of its 98 spawns are on
sea tiles carrying a land character, and 247 of its 431 unit names are not in
its own EDU. Its `descr_strat.txt` does the same with 72 of 150 characters. The
reason is not established here and 32c's baseline rule is why it refuses
nothing.

`tests/test_spawns.py` **41/41**, new. Seven suites green; `test_campmap`
108/112 and `test_campstrat` 96/100 are the DaC-build numbers and **both are
identical on a stashed tree**.


**Phase 36 is done - a region's colour, changed, closed 2026-09-16, beta line,
committed and uncut.** The write-up's premise is withdrawn.

**A recolour does not renumber, and that is the whole finding.** It was scoped
on "changing one colour can renumber every region after it", which is the one
thing a recolour cannot do: a region ID is the order a colour is **first met**
in a row-major scan, so it is a fact about where a province's pixels ARE, and a
recolour moves no pixel. Measured by renumbering both installed maps with one
province recoloured, the first in the scan and one in the middle: **not one ID
moved in any of the four cases**, and zero again off disk after a real save. So
the panel does not show which regions move, **it says that none do** - which is
the reason to press the button, because the create wizard and the delete both
warn that they renumber and anyone who has read those will assume this does too.

**The one case that renumbers is a merge, and it is refused.** Painting a
province in another province's colour makes two colours one and takes a province
off the map: measured on DaC, **51 IDs move and `Celebrant_Province` is gone**.
The other three refusals are the ones `start_region` already makes, because a
colour is a key and the ways a key can be wrong do not depend on the record
being new.

**Every tile of the colour, not a bucket.** 8 of DaC's 200 regions and 10 of
Reforged's 199 are not one connected blob; a bucket from `Forodwaith_Province`'s
anchor reaches 27,083 of its 40,995 tiles and would leave **13,912 behind in the
old colour**, which is Phase 40's undeclared province made on purpose.

**One real defect, and the existing guard found it by refusing its own save.**
`_emptied` compares declared colours against painted ones, and mid-recolour the
pixels are the new colour while the record still names the old - exactly the
fault it looks for. It now reads the pending record change for that one
province and judges every other one as before, so a recolour that painted over a
neighbour still empties it and still refuses. The mirror case, undoing the
stroke and then saving, is caught by name rather than half-written.

**And the thing that makes IDs matter was counted for the first time.** The
create and delete warnings both end "a script that names a region by number now
names a different one". That script exists: **141 live numeric region references
on DaC** - 76 in `export_descr_ancillaries.txt`, 62 in
`export_descr_character_traits.txt`, 3 in `campaign_script.txt` - and 3 on
Reforged. Whether DaC's 141 are still *correct* is not claimed: the comments
beside them are informal and a string match against the scan order produced
disagreements that were the matcher's fault.

`tests/test_recolour.py` **47/47**, new. Eight suites green; `test_campmap`
108/112 with its four pre-existing failures, and `test_mapcheck`'s only red is
the one-second timing bar, which **a stashed tree fails harder on the same
machine** (1,522 and 1,840 ms against 1,214 and 1,227).


**Phase 35 is done - rebels right in place, closed 2026-09-16, beta line,
committed and uncut.** The scoping was right that this is a join and a screen
rather than a format, and wrong about how much of it was missing.

**Three of the four things it called missing already existed.** What a rebel
faction can field is the Minor Files rebel form, which lists the `unit` lines
and resolves each against the EDU. Changing the assignment from the province
end is the `rebels` box on `cmPick`. Lighting its provinces is `info_rebels`
through `_by_value`, which builds one group per faction - measured at 38 groups
on DaC, one per named faction - and the group filter is the highlight. **The one
thing nothing anywhere did is the reverse: take a rebel faction and see its
provinces.** So what landed is that list plus the one operation the rebel end
has and the province end does not, assigning many provinces at once. **Not a
rebel faction editor**, which is 32c's ruling made again: that record is Minor
Files' and works there.

**There is no rule here and the measurement is why.** The tutorial this was
scoped from complains of Bulgarian rebels spawning in Serbia. On both installed
mods **not one province names a rebel faction that is not declared** (DaC's 200
records name 38 of 42 blocks, Reforged's 199 name 27 of 30) and **not one of the
248 `unit` lines names a unit the EDU does not have**, in any case. A wrong
assignment is a *valid* assignment somebody did not mean and no rule separates
the two. So this ships no `mapcheck` rule and no repair, which is more honest
than a rule that fires on a correct file.

**What it did turn up is `chance`, and it lives in the other file.** **Reforged
sets `chance 0` on all 27 of the blocks its provinces name**, so every one of its
199 provinces points at a faction that will never spawn - province rebels are
switched off across that whole mod, uniformly. DaC spreads it: 2 on 29 blocks, 4
on 7, 6 on one, 10 on one, and `No_Rebels` at 0 on the 9 provinces meant to have
none. So `chance 0` is an idiom, a rule flagging it would be wrong 208 times,
and what it earns is the number on every row.

**Three blocks no province names are not orphans.** Each mod declares exactly one
block per non-`peasant_revolt` category, named after the category, and the engine
spawns those by category. Without that exemption the reverse list calls three
correct blocks dead on every mod. What survives it is real: **two on DaC**,
`Ent_Rebels` and `Saralainn_Rebels`, declared with units and named by nothing.

**The defect it led with is in shipped work.** The region record editor wrote the
base `descr_regions.txt` whatever campaign was on the screen, while the delete
beside it has always honoured 22c. **Reforged's Fellowship ships its own copy and
the two differ in eleven records**, so a save there wrote a file that campaign
does not read. Its other half: `apply_region` deleted `base/map.rwm` alone and
Fellowship ships its own, 14 KB different, so the stale one stayed where the
engine looks first. Fixed at four levels.

`tests/test_rebelpools.py` **68/68**, new. Ten other suites green;
`test_campmap` is 108/112 and **a stashed tree gives the same four failures by
name**, all DaC-number checks against a mod build that has moved.


**Phase 34 is done - a climate is a slot, not a thirteenth name, closed
2026-09-15, beta line, committed and uncut.** The scoping was right about the
files and wrong about the operation.

**The tutorial it names withdraws its own central claim, eighteen posts later,
and the installed mods agree with the thread rather than with the how-to.**
wilddog: a climate the engine does not already know by name is not read by
`descr_geography_new.txt`, the exe looks to be hard coded to those names, and
the answer is to amend an existing one "including the unused1 and unused2
names". Measured here that is not an opinion: **all four installed mods declare
exactly twelve climates, the same twelve in the same order**, and not one added
a thirteenth. **Divide and Conquer has a wholly custom 248,370-tile map and took
a slot over** - `unused1` on 18,970 tiles and `unused2` on 192, called Harondor
and Lorien in `text/climates.txt`. Reforged did the same at 5,466 and 182. So
the operation this adds is the one both big mods performed by hand.

**`descr_geography_new.txt` is the ceiling and it can be read on one mod.**
Vanilla Redux is the only one here shipping the text file rather than just the
compiled `.db`: fifteen top-level blocks, three of them settings sections and
**twelve of them the twelve climates**, four as a bare name and eight as
`<name> modifies <base>`. Taking a slot over is therefore offered first and a
new name second, with that file named as the reason - as a warning, not a
refusal, because three mods in four ship only the `.db` and the strat map draws
a new name perfectly well.

**Four writes, and `map_climates.tga` is not one of them.** The two text files,
the UTF-16 display name (or the `.strings.bin` - two of the four have no `.txt`
at all), and the lookup list when the mod has one. **Painting stays the
brush's**, which is 28b's ruling: what this writes is the colour the brush can
then use.

**Three facts the write-up did not have.** The lookup file is **already wrong in
the wild and it is the tutorial's fault** - its step 4 prints `volcanic` in the
lookup while its step 3 leaves it out of the declared list, and Reforged and
Vanilla Redux ship exactly that; reported, never repaired. A take-over
**strands** the tiles its old colour is on and the count is said out loud, which
is why `claimed_tiles` and `orphan_tiles` are two numbers. And the ground types
in a new block are **the mod's own**: three mods name sixteen and Vanilla Redux
names seventeen, the extra one `impassable_shrouded`, so a constant would be a
line short on one mod in four.

**One defect found on the way, and it is in `mapvocab` rather than in this.**
The climate-block regex took `climate <name>` followed by whitespace and a
brace, so **a comment after the header dropped the whole block** and a declared
climate read as undeclared. No mod annotates `descr_climates.txt` - but all
thirteen of Divide and Conquer's blocks in
`descr_aerial_map_ground_types.txt` are annotated that way, and the two files
are edited together. It mattered now because `climatenew`'s own block finder
skips the comment: the panel would have offered to add a climate that was there
and then overwritten it. All four mods read identically before and after.

`tests/test_climatenew.py` **110/110**, new. Six suites re-run clean after the `mapvocab` fix and all green - `test_mapterrain` 84/84, `test_campaint` 185/185, `test_mapquery` 118/118, `test_campevents` 86/86, `test_web_modules` 75/75. `test_campmap` is 143/148 and `test_mapcheck` 104/105, both **the pre-existing failures and no others**: campmap's five are the DaC-number checks this file already records, and mapcheck's one is `every finding carries a place to go and look`, which a stashed tree produces identically. **One of those two was nearly believed wrongly** - the first sweep had `test_mapcheck` at 103/105 with the rule set taking 1085 ms against a one-second bar, and it was the dev server and a browser running beside it: 804 and 817 ms with them stopped.


**Phase 30 is done - a missing texture without the pink, closed 2026-09-15,
beta line, committed and uncut.** The feature is as scoped and the premise
underneath it is now wrong.

**"This is not the installed mods at rest. It is the paint tool" was true when
it was written and is not true now.** `vanilla_kingdoms_uncompromised` has
**159,855 pink tiles - every land tile it has, 57.6% of its map** - because it
ships **no `terrain/aerial_map/ground_types` folder at all**; its aerial
textures are inside the packed data the way the stock game's are, and nothing
here reads a `.pack`. Tick the terrain on and the whole land mass is magenta.
That is what the report is about, and it is a mod at rest rather than the brush.

**One sentence instead of thirty.** `plan` checks the folder before the
filenames and says it once, naming the folder and the count, rather than writing
a row per texture that blames the aerial file for a folder that is absent. Ten
rows against thirty-nine, pink total unchanged at 159,855.

**The colour.** `GAP_FILLS` is magenta (the default), a neutral dark grey, and
the sea - the honest answer for the case every gap on DaC is. **A choice of how
a gap is drawn and never a choice to hide one**: the count stays on the row and
`terrain.texture` stays in the Check panel, and the suite checks that the count,
the gap rows and every tile that did draw are identical whichever fill is asked
for. It is in the server's disk-cache token and in the browser's own key, or two
colours share one picture.

**One pre-existing red was this all along.** `test_mapterrain`'s "every texture
it draws with is really in terrain/aerial_map/ground_types" was asserting a fact
about the mod rather than the tool. **84/84 against 72/73**, and
`tests/test_web_modules.py` **75/75** against 66.


**Phase 33 is done - T10, G2 and G4 in one sitting, closed 2026-09-15, beta
line, committed and uncut.** Three S items that were separately rated five
stars. Each of the three turned up a measured fact the write-up did not have.

**T10:** `c` copies the tile under the pointer, or the centre of the view when
the pointer is off the map, as `x 109, y 147` - the form **measured off
vanilla's own `descr_strat.txt`**, where every `character` line ends that way.
It copies the **game** y and not the image one; the two differ by counting from
the bottom, and a copy of the image y would put a general on the wrong side of
the map. *The write-up's "the shift-X detail is the model" has no referent
anywhere in this tool or its history.*

**G2:** `mapquery.set_music_region` is the third and last call against
`descr_sounds_music_types.txt`, and it is the drop and the add in order.
`campfiles` has a fourth `what`, and it is the odd one - the file is beside the
map layers rather than in the campaign folder, so **no campaign is sent** and
`map.rwm` is not deleted. A move changes **exactly two lines** and the line
count does not. Two states reported rather than tidied away, both real here:
**58 provinces of `vanilla_kingdoms_uncompromised` are under two music types**
and **2 of Vanilla Redux are named twice inside one**.

**G4:** the legion is the third key a province is read through, and **the only
one that need not name this province**. DaC is the one installed mod that writes
the line - 199 of its 200 records - and only **80** point at the record's own
name; the rest point at another province's key or a settlement's. So the row
follows the line and the label says when the key is somebody else's. **115 of
DaC's 116 distinct legion values already have a line in the names file**; the
one that does not is `Thorenhad_Province`, on `Suduri_Province`, which the panel
now says out loud.

`tests/test_web_modules.py` **66/66** (was 54), `tests/test_campfiles.py`
**101/101** (was 92), `tests/test_mapquery.py` 118/118,
`tests/test_namekeys.py` 64/68 against a clean tree's 63/67.


**Phase 28b is done - the brush is over the map and the tooltip stops moving,
closed 2026-09-15, beta line, committed and uncut.** `.cmbar` is two rows: the
view controls it has carried since 16c, and the arm button, the five tools, the
size and shape and the target layer. A stroke is made with the eyes on the map,
and a control you look away from to reach is a control you lose the stroke to.
The panel keeps what is read rather than reached for - the palette, the wizard,
undo and redo, the save, the unsaved count. `cpaintWire()` became
`cpaintWireIn(box)` so both places wire the same controls.

**`paint_row` is a habit and rides in `cmapLayerState`; `p.on` does not.** A
named view that armed the brush would be a view that starts editing a map, and
the suite checks the snapshot reads the settings and never the paint session.

**The tooltip's frame is exact, not nearly right.** Four causes removed as
scoped - a head of two lines whether or not it has them, a row per layer the
manifest names, a markers block of `CMAP_TIP_MARKS` lines while that layer is
ticked, and a width rather than a maximum with everything clipped on its line.
**The fifth was not in the write-up and it was the last pixel**: `.count` is
11px against 11.5 under `align-items:baseline`, so any row carrying a code moved
every row below it by one. Six probes now give the same 320px width, the same
246px height and the same ten row positions **to the pixel**.

**Three layout rules the scoping did not have**, all about what a toolbar does
to controls built for a 336px column: the tools are a five-column glyph-over-word
grid and on a strip that was 107px of covered map; `.cptg` is `flex:1 1 100%`,
which is what gives the layer picker its own row in the panel and what pushed it
onto a second line here; and an absolutely positioned flex column with wrapping
rows picks a narrower width and wraps inside it, so the bar needs
`width:max-content`. Two rows, 73px, 844 of 1202px on DaC.

**The same lesson as this morning, twice in one day.** Both halves passed every
check while the bar was three rows tall and the tooltip still drifted. The
checks read the source and the source was right; the browser said otherwise.
`tests/test_web_modules.py` **54/54** against 34/34.


**Phase 28a is done - the campaign map's side column is a tab strip, closed
2026-09-15, beta line, committed and uncut.** `#cmSide` was sixteen panels
appended one under the last, and on a 1600px window the strat models sat four
screens below the fold. `CMAP_TABS` is the grouping table - Map, Validate,
Query, Paint, Province, Campaign - and a tab is a **group** of panels, because
sixteen tabs would be the same column laid on its side. Validate is a tab of its
own, which the user asked for by name. The layer stack is in **no** tab and the
suite asserts it, which is 20a's ruling standing.

**Grouping cost the fifteen panel modules nothing.** Each group is a `<div>`
that is hidden or not and every panel keeps the id its own module already writes
into, so only `campforts.js` changed, by one line.

**"Switched to, once" is once per map, and the first draft had it wrong.** It
re-armed the automatic switch on every manual tab pick, which is the obvious
reading: somebody on Paint clicking province after province would be dragged to
Province each time. `cmapSurface` switches once and marks the tab with a dot
after that, which is also what gives the dot any work to do.

**The layer stack had to be capped, and the scoping did not say so.** At its
natural height it is **794px on DaC** in an 842px column, so the tab body got
nothing. `.cmside > .cmlayers` is `flex:0 1 auto` with `max-height:45%` and its
own scroller; `.cmbody` scrolls between the strip and it.

**Two faults only the browser found**, both invisible to the checks because the
checks read the table rather than the layout: `.cmgroup{display:flex}` beats the
UA sheet's `[hidden]`, so all six groups showed at once; and the collapse
control was on the end of a strip that wraps to two rows at 336px, so it landed
wherever the wrap left it. `tests/test_web_modules.py` is **34/34** against
22/22.

**A repair that was not the phase.** Two CSS blocks in `web/index.html` had been
written one character per line by a bad edit earlier in the session - valid CSS,
which is why nothing went red. Both rebuilt, and the whole file scanned for the
shape.


**Phase 43 is done, and almost all of it was already built - closed 2026-09-15,
beta line, committed and uncut.** The write-up said the toolkit reads the three
rosters and will not write any of them. It has written all three since 16j:
`stratcamp.plan_campaign` takes `what="rosters"`, `_roster_splice` replaces each
list where it stands, `roster_block` keeps the block's own indent, the campaign
is a query parameter so it is per campaign, and the Who plays tab is already the
three-way radio per faction the phase asked for.

**"Missing four times over" was four guards read as four refusals.** The line
*"this would change the playable, unlockable or nonplayable lists"* is a
settlement edit, a character edit and a delete each refusing to touch a roster
nobody asked about. `_guard` already exempts the three saves that may move a
name. No writer was owed.

**What was genuinely missing is the refusal, and that landed.**
`camp.no_playable` was a warning, so a save that moved every faction into
`nonplayable` went through. It is fatal now, **and only when the save is what
empties the list** - `check_rosters` takes the lists the save started from as a
third argument, and passed nothing, which is the whole read path, an empty
`playable` list is still only reported. A flat fatal would have refused the save
of a campaign that already had none, which is the one file where this screen is
the repair: 40's ruling, a second time. All six campaigns here write at least one
playable faction - 26, 27, 31, 18, vanilla's 5, the prologue's one - and the
prologue also writes an empty `unlockable` block, so an empty list stays a shape
the writer keeps. `tests/test_stratcamp.py` is **114/115** against 112/113.

**The one failure is older than the phase.** Vanilla Redux writes
`random_persona_weights 15 42 25 18` on its campaign header and `stratcamp` does
not know the word, so part 2's header-words check is red on that mod. The line
round-trips; it is a reporting gap of the `marian_reforms_activated` shape, and
it is not scoped anywhere yet.


**Phase 31 is done - three rules, one repair, no web change, fixed 2026-09-13,
beta line, committed and uncut.** `river.fourway` is a river tile with river on
all four sides; `river.no_source` is a four-connected component with no white
source anywhere along it; `feature.ford_in_sea` is a crossing whose own
altitude reads sea and whose four neighbours do too. **All three find nothing
on any of the five maps installed here**, which is the point of them - they are
rules for a map being drawn, not faults anything ships. The whole set still
runs on DaC in about 650 ms against the 659 measured before, so the one-second
bar has lost nothing.

**The scoping's numbers held this time.** DaC's 95 river components and Third
Age Reforged's 86 came back exactly; two more maps were added to the
measurement, `vanilla_kingdoms_uncompromised` at 73 and `Vanilla_Redux` at 46.

**`feature.ford_in_sea` needed a half the write-up did not have.** "A cyan tile
whose four neighbours are all sea" is what separates a ford in the ocean from a
legitimate coastal crossing, and on its own it is not the defect: `sea_mask`
subtracts **every** cyan pixel unconditionally, so the hole in the ocean only
exists where the tile's **own** altitude reads sea. The rule asks both, and the
message and the repair are true because it does.

**One repair of the three, and the other two are refused on the record.** A
four-way crossing is repaired by removing one arm, and which arm is the map
author's intent; a sourceless river is repaired by painting a source at the
head of the course, and which end is the head needs `map_heights.tga`, the same
second layer that put Geomod's coastline rule out of scope. `ford_none` clears
the crossing to no feature, the heights already say sea, and the suite asserts
the sea mask closes over the tile afterwards. `map_features.tga` is one pixel a
tile, so `_plan_fords` has no block to fill.

**And the new rule found a flaw in the old fixtures.** All three existing river
fixtures painted courses with no source pixel on them, so each began reporting
two findings and tripped `broken(...)`'s "did breaking one thing report only
that thing" check. Each now paints its source. `river.isolated` is better for
it: it is a lone **source** pixel now, which is Mylae's check 4 and the vanilla
`(175,14)` case the rule was measured against.

`tests/test_mapcheck.py` is **104/105** against 93/94 before, the one failure
being the documented `every finding carries a place to go and look`. Eighteen
suites were run against a clean checkout of the previous commit as well as
against this tree and every failing check name is identical in both.

**Two things still to pass back to Mylae**, both from the scoping and both
still true: vanilla trips his orphan-source check at image (175,14) and his
port makes it an `error`, so his validator calls vanilla broken; and the tool
he ported from cannot open either installed map, because both ship
`map_features.tga` as RLE.

**Phase 40 is done, and it was four defects rather than one - fixed 2026-09-13,
both lines, committed and uncut.** The scoped fix is one line and it is the
smallest of the four: `campaint.new_record_lines` wrote the resources line only
when the list was non-empty, so a province created without resources reached
`descr_regions.txt` as an eight-line record in a file of nine-line records, and
the record is read by position. It always writes the line now, `none` when
there is nothing to put on it.

**Three of the write-up's premises were wrong, and measuring them is most of
what the session was.** It said no real record uses the literal `none`: vanilla
writes it on **18 of its 112** records, Vanilla Redux on **78 of 252** and
`vanilla_kingdoms_uncompromised` on **all 853** of its own. So `none` is not a
stand-in chosen here, it is what the empty case already looks like in the files
this writes beside. It said not one of the 510 records omits the resources
line: DaC's last record, `lol`, has 662 painted tiles and no resources line.
And the crash was inferred from the format being positional - **which the
installed DaC contradicts, because it ships exactly that record and the mod
plays.** The crash claim is withdrawn. A game run was named as the first thing
this session should do and it is not owed any more: the mod on this machine is
the experiment, and it already answered.

**Which is why the new check is a warning and not a refusal.** `check_record`
now takes a third argument, `campmap.file_shape(rf)`, and reports a record
short a line its neighbours all write - the check that would have caught the
writer. Fatal was wrong twice over: DaC ships a short record that plays, and
`plan_region` turns a fatal finding into a refusal, so it would have trapped
the one person who could fix it, because **the save is what rewrites the
record**. The shape is counted off the records rather than off their line
counts, which is the distinction the phase turns on: `legion:` is keyed rather
than positional, comments and blank lines sit inside a span, and DaC's records
run to ten lines where vanilla's run to nine. It fires **once** across the
1,616 records installed here, on `lol`, which is right.

**The same defect was in the edit path, and the write-up never looked there.**
`render_block` *dropped* the resources line when the last resource was cleared
off a record - the identical eight-line record, reached from the region panel
rather than from the wizard. It writes `none` there now, and
`tests/test_campedit.py` had a check asserting the old behaviour, which is the
defect written down as an expectation.

**`none` was being read as a resource named `none`.** That put "neither a
hidden resource the EDB declares nor a trade resource descr_sm_resources.txt
names" on **931 records** of the two installed mods that write it - every one
of `vanilla_kingdoms_uncompromised`'s 853, and 78 of Vanilla Redux's - and
listed it among a province's hidden resources in the query table. A lone `none`
is the empty list now; `none, gold` is still two resources. The line on disk is
untouched, so all five installed files still round-trip byte for byte, and the
region panel already drew the word "none" under an empty chip list.

**And the largest of the four was ours rather than the format's: DaC has 200
regions and this read 199.** DaC writes one name line with a stray leading
space, ` Erebor_Province`, and the indent is the whole of the first reading -
so it was body to the record above it and `Withered_Province` swallowed
Erebor whole, twenty lines, **reporting no problems**. Erebor's **517 painted
tiles** came out of here as land declared nowhere: no name in the hover,
nothing to click, a fatal `region.undeclared`, and its settlement marker
reported as an orphan. That orphan was **written into the source as a fact
about DaC** - `RegionIndex.orphan_settlements` said "a province painted on the
map and never written down", and `tests/test_campmap.py` asserted
`== [(339, 65)]`. It was a fact about this module's reader. `_resplit_runs`
splits any record holding two colour lines, which is a signal no well-formed
record can give, so every other file passes through untouched; `parse_block`
reads a record back whose own name line is indented, since `record_text` hands
out the file's own bytes. All **1,504** records of the four installed mods go
`record_text` -> `parse_block` -> `render_block` unchanged, and a block that
has genuinely lost its name line is still refused.

`tests/test_campaint.py` has sections 4c and 4d (**185/185**, was 168),
`tests/test_campmap.py` section 1 has the run-on record (**143/148** against
136/141 stashed, the same five DaC-build failures), `tests/test_campedit.py` is
**139/139** against 138. **Eighteen suites were run against a clean checkout of
the last commit as well as against this tree, and every failing check name is
identical in both.** Nothing regressed.

**One thing left as it is, deliberately.** `test_campview` asserts "the other
undeclared colour is the 517-tile province - the hole 16a found, now measured".
That province is Erebor and it is declared now, so the sentence describes a bug
that is gone - but the check fails on this DaC build either way, for the
hard-coded numbers beside it, so rewriting it would not turn it green. It is
one of the documented DaC-number checks and it needs the build sorted out, not
a new assertion.

**A colour in `map_regions.tga` is not a province - fixed 2026-09-13, beta
line, committed and uncut.** A second report of *no region*, this time on
`Vanilla_Redux`, and the ceiling fix below did not cover it. That map is
295x189 with **252 records and 258 colours**: the 252, black for the 252
settlement markers, white for 146 port pixels, the sea, and **three more shades
of the sea** - `(41,141,243)`, `(41,140,235)`, `(41,141,237)`, within ten of it
on one channel, 591 pixels between the three. The ceiling was measured against
`rgb.getcolors()`, so 591 pixels of paint-program noise refused a map that is
comfortably inside it, and the screen said no region on every tile.

**The two questions had been one number.** How wide a label has to be is ours
and is about the file: every distinct colour needs one, markers and sea and
noise included. How many regions a map may have is the engine's and is about
`descr_regions.txt`. `_label_image` now takes no limit at all - it picks `bytes`
or `array("H")` off the census and refuses only past `MAX_LABELS`, which is the
width of the label - and the ceiling moved into `build_index`, counted off the
records it already had in hand. `mapcheck`'s `layer.colour_cap` had the same
conflation and the same fix: it counted `by_key`, which is 202 on DaC against
199 records, and 202 is over the engine's 200 - a false fatal on a map that
plays. Both now count declared regions.

Vanilla Redux indexes unmarked in **84 ms**: 252 regions, 252 settlements, 146
ports, 16-bit labels with nothing ticked anywhere, and the four sea shades land
in the manifest's `sea_colours`, which has always known what to make of them -
the refusal never let it look. `vanilla_kingdoms_uncompromised` is still refused
unmarked and the refusal now says *declares 853 regions* rather than *856
distinct colours*. DaC and Reforged are byte for byte what they were.

**mapcheck could not see that map at all, and now can.** Eleven rules that read
`not checked - map_regions.tga: ...` on Vanilla Redux now run, and they have
things to say: five second settlement pixels, five provinces with no settlement
pixel anywhere on them, four ports on tiles the engine reads as sea, one
settlement standing on Impassable, and the region cap at 252 against 200.
Sixteen fatal findings about a real map that were invisible while the index
refused to build.

**`text/export_units.txt` saved as anything but UTF-16 took the whole unit list
down - fixed 2026-09-13.** From the same report: `Couldn't open the transfer`,
`UnicodeDecodeError: 'utf-16' codec can't decode bytes in position 0-1: Stream
does not start with BOM`. `Mod.loc` called `localization.parse_file` with no
guard while `Mod.building_loc` twenty lines below it had one, and `loc` is
warmed inside the registry lock on every `/api/units` - which is the first thing
`openComposer` awaits. One names file saved out of Notepad as UTF-8 and the
destination mod could not be read at all.

`localization.read_file` now reads the file off its byte-order mark and returns
what it found with it; `save_encoding` writes it back that way, because
`utf-8-sig` reads a BOM-less file perfectly well and then adds a byte on the way
out. The one exception is an 8-bit file and an edit that puts a character in it
8 bits cannot hold, where "as found" is a crash on save: that goes out as UTF-16
and the warning says so. The three write sites - `transfer.py` and `edit.py`
twice - carry the encoding through `plan.loc_encoding` rather than the module
constant. All four shapes round-trip byte-identical;
`tests/test_parsers.py` has the section, 18 checks.

**The map ceilings are the mod's engine's, not ours - fixed 2026-09-13, beta
line, committed and uncut.** Reported from use: `vanilla_kingdoms_uncompromised`
read *no region* on every tile. It is 823x337 with 856 colours in
`map_regions.tga`, and the label image `campmap._label_image` builds was one
byte a tile with a hard refusal over 256. The refusal raised out of `cm.index`,
`campmap.view` fell to its degraded branch, the manifest carried
`"regions": []`, and the browser's `byKey` was empty - so every tile honestly
reported what the manifest said, which was nothing. The 510-a-side cap said the
same thing about the same map in the layer findings.

Both numbers are in the **vanilla executable**, which is what M2EX replaces, so
both now hang off the mark a person already ticks on the Home card:
`CampaignMap.uncapped` is the one place the map half asks, `label_limit` is what
`build_index` is given, and past 256 the labels are a 16-bit `array("H")`.
Everything that reads them subscripts and does not care; the two that handed the
buffer to Pillow do - `mapquery.render`'s palette swap, now `mapquery._paint`
with a second form, and `regiondel._mask`, now one `map` through a table as long
as the label range. `mapcheck`'s `layer.colour_cap` and `campaint`'s paint
warning are dropped for a marked mod the way the record caps already were.

**Unmarked, the refusal now says what lifts it** and the manifest leads with it:
`view`'s degraded branch used to write `cm.check_layers() or [str(exc)]`, so on
this map - which had a layer complaint of its own - the reason the index would
not build was thrown away. That one `or` is why the screen said "no region"
with nothing anywhere saying why.

Measured on the mod: index 472 ms, manifest 600 ms, adjacency 119 ms, legend
856 rows in 23 ms, `_paint` 28 ms against 1 ms for DaC's palette path, `_mask`
9 ms against 6. Driven through the running server end to end: 854 regions, 853
settlements, 333 ports, and a click names `Kaiwa_Bikeyand_province` on every
layer at once. `tests/test_campmap.py` has a new section 6, 800 one-tile
provinces written here, and its real-mod loop no longer assumes a map is inside
the vanilla ceilings.

**The mod on this machine is still unmarked**, so the map screen still says no
region on it - with the reason at the top of the side panel now. One tick on
its Home card is the whole of it. Six suites that tracebacked on it were fixed
on the way past; see **In-progress detail**, which also has the one real bug
this turned up and did not fix.

**Two blocks, set by the user on 2026-09-12 after rating 38 of 39 candidates:
the whole campaign map first, then the mercenaries.** Everything else is in
`ROADMAP.md`'s *Future roadmap*, rated and unscheduled, to be started when both
blocks are done. Twenty sessions in all; **29, 40, 31, 42 and 41 are done**,
so fifteen are left and two of those are subreleases.

**Block one, the campaign map** - ~~29~~, ~~40~~, ~~31~~, ~~42~~, ~~41~~,
**43**, 28a, 28b, 33, 30, 34, 35, 36, 37a, 37b, 38.

**And six sessions that are in neither block, added 2026-09-13** after the user
asked for a pass over Mylae's non-map screens: Phases **44-48**, all six
subreleases on both lines, sitting after block two until the user moves them.
Write-ups and their own order table in `ROADMAP.md`.

**Phase 42 is done - the per-location art report, fixed 2026-09-14, both
lines when a cut happens, committed and uncut.** The copier was never at fault
and the re-measurement held: `_asset_hits` finds every symbol file for all 31
DaC slots, `want_art` defaults on, `apply` copies each hit and logs it for undo.
A clone simply gets what the donor has, and **the one warning this module had
fires only when the whole scan comes back empty** - banners and unit-card
folders are almost always found, so it never fired however many individual
places came back with nothing. `ART_PLACES` is the nine places a faction's art
lives and `art_gaps` names every one the clone came away from empty-handed,
with which of four reasons: the donor has none either, the destination already
exists, a longer-named faction owns the name, or the mod has no such folder.

**The scoping's four-folder table came back exactly, and one fact under it was
wrong.** It said Reforged's `fe_symbols_80` holds 17 files named for vanilla
slots. It does not - **Reforged's copy of that folder is empty**, and the 17
vanilla-named files are **DaC's**, which is why DaC scores 17 of its own 31:
DaC keeps the vanilla slot names and puts LOTR factions in them. Same
conclusion, different fact underneath.

**And the report is far wider than the report was.** Nine places, four mods,
**every one of the 121 faction slots swept as a donor: 253 empty places, and
only 50 of the 121 donors get art everywhere.** Not one of Reforged's thirty
factions fills every place - all 30 miss the 80px symbol, 16 the captain card -
and `vanilla_kingdoms_uncompromised` is worse than any of them at 146, with 22
of its 35 donors missing the 24px button, the 80px symbol, the in-game symbol
and the banners each. **All 253 are the same reason**, the donor having none;
`exists`, `rival` and `absent` are real, reachable and produced by no installed
mod, so all three get a fixture rather than a claim. `exists` is the
leftover-art case - a mod still shipping a file named for a faction it no
longer has - and was the silent branch before this. Measured on the way past
and worth knowing: **the repair path copies no art at all**, because
`factionaudit.repair_plan` builds its plan by hand and never scans.

`tests/test_factionclone.py` is **74/74** against 64, checking the report both
ways - no place reported empty that got art, no empty place left unreported -
and each reason against the disk rather than on trust.
`tests/test_factionclone_apply.py` is **39/39** against 30, a second synthetic
mod producing all four reasons at once and proving the `exists` skip leaves the
file that was already there byte for byte and out of the undo manifest. Driven
end to end on Reforged through the running server: cloning `aztecs` names four
places with their reasons and the header reads *4 art place(s) empty*.

**Still open on 42: the reporter's own mod.** The user does not have which mod
or which donor, so the end-to-end reproduction against the report itself was
not done. If a second cause exists, this report is what will show it - a clone
that comes back with **no** empty places and still has a blank button is a
different bug from the one closed here.

**Phase 41 is done - the names merge, and the rule that made 58 factions
unsaveable - fixed 2026-09-15, both lines when a cut happens, committed and
uncut.** `merge_section` / `merge_names` / `merge_block` sit in `minorfiles.py`
beside `check_names`, behind that module's own plan/apply pair, with `merge` and
`dedupe` as real actions on the names tab. Three of Mylae's are deliberately not
copied and each is a check: his preview calls a source name *skipped* when
dedupe is off and it is in fact appended (`present` is 0 whenever nothing was
skipped); his Merge button is live with no source, where the only thing it can
do is dedupe, so that is its own button and merging nothing is refused; and his
serializer drops `settlements`, which ours carries. A section only the donor has
is created rather than dropped, indented to match the target's own and with the
blank line real files put between sections.

**The phase could not run its own suite, and that is the bigger half.**
`test_minorfiles` had been dying in the real-mod sweep on `Owaib Cyfeiliog`
since the two vanilla mods were installed, and nobody saw it because **stderr
and buffered stdout interleave** - the traceback landed mid-output and the suite
merely looked like it had one failing check. That is also why the 2026-09-14
sweep listed it as failing with no count.

**`render_names` refused any name with a space, and 2,513 of the four mods'
34,923 names have one**: 45% of every surname (`de Avena`, `of Anglesey`), and
90 characters and 10 women that are not mistakes either - `al Adid`, `Imad ad
Din`, `Arigh Boke`, `Yax Kuk Mo`, `Hywel Dda`. **58 factions across Vanilla
Redux and `vanilla_kingdoms_uncompromised` could not be saved at all**, because
the save refused the very list the form had just handed it; all 121 of all four
mods save now. The rule is replaced by the one real constraint - a name may not
BE a section keyword, since `parse_names` would read it back as a heading - in
one place, `name_fault`, because the old rule was enforced in three and wrong in
all three. **The first draft of the fix relaxed it for `surnames` alone**, on a
sample that happened to be all surnames; the per-section count caught it and the
source says so.

`tests/test_minorfiles.py` is **221/224** against 153 green with a crash before,
including a merge applied to the fixture and undone with every other faction
byte for byte on both sides. Driven end to end on Vanilla Redux: `egypt` taking
`turks` and `moors` previews characters 80 -> 207, surnames 55 -> 246, women
36 -> 116.

**The three the crash was hiding were `descr_sm_resources.txt`, were handed on
as their own job, and are done - `test_minorfiles` is 225/225, green for the
first time.** Neither `is_slave` nor `localised_name` is in `Reference/`, so
both were measured off the mods. `is_slave` is a bare flag like `has_mine`.
**`localised_name` turned out to be the answer to a bug rather than a keyword to
tolerate**: the two mods that write it use it for exactly the three resources
`resource_tag` derives wrongly, because `camels`, `elephants` and `dogs` are
keyed **singular** (`SMT_RESOURCE_CAMEL`) where every other resource including
`slaves` matches its own plural. The tab had been showing **no name at all for
those three in every installed mod** while reporting nothing wrong - "The
Carrock", "Beacon of Gondor", "Horses" in DaC, "Mumakils" in Reforged. And the
31-resource mod **strengthens** the edit-only refusal instead of disproving it:
`glass`, `honey` and `salt` appear in exactly one file in the whole mod, their
own definition, so an unknown `type` being read and ignored is now demonstrated
rather than asserted. The behaviour stands; the sentence was what needed
fixing.

**Start with 43.** 41 is Mylae's names merge. 43 is the playable / unlockable /
nonplayable toggle the user asked for: we parse all three rosters, print their
counts on the campaign card, and refuse the edit in four separate modules with
the same sentence, which is one writer owed rather than four.

**31 and 41 both come from Mylae's 2026-09-12 push and were asked for by the
user on the day.** 31 shrank from four river rules to two when the diff was
measured against our own (`river.rejoin` already catches the 2x2 block,
`river.isolated` already catches the orphan white source) and gained a third
that is ours rather than his, `feature.ford_in_sea`. 41 is his names merge,
which we have no equivalent of at all.

**Then 28, the right menu as a tab strip**, and it is still the enabler: every
later panel lands on it, Phase 32's screen goes onto the right-hand column, and
building it in the old sixteen-panel stack is work done twice. 40, 31 and 41 go
in front of it only because none of the three lands a panel. **Then 33**, three
separate five-star S items in one session (T10, G2, G4), the cheapest five-star
work on the list. The rest of block one is in `ROADMAP.md`'s order table, and
two of its placements are deliberate rather than arbitrary: **30 before 34**,
because declaring a climate without its textures is the largest field of pink
anybody will ever produce here, and **35 before 32**, because it is the same
two-way panel over a file that is already fully parsed.

**Block two, the mercenaries** - 32a, 32b, 32c, then 39. The big one.
`mapquery.parse_mercenaries` keeps a pool's name, its regions and its unit names
and throws away every gate on the line, so 32a is a real record in a new
`mercpools.py` that becomes the one parser; 32b is the two directions and the
four joins, all against modules we already own; 32c is five `mapcheck` rules and
the one repair that has a safe answer. Already measured: DaC names 2 mercenaries
absent from its EDU, Third Age Reforged names 33, and `Mt-Gram_Province` is in
two pools in one campaign, which that file's own header forbids.

**The cut-as-it-lands rule of 2026-09-09 is SUSPENDED AGAIN**, from
2026-09-12, immediately after Phase 29 went out under it. The user: *"from now
on unless i mention it dont move to releasing it and just commit to master"*.
So a phase now ends at **commit to master** - no build, no tag, no upload and
no Discord post - and the user says when a cut happens. When one does, 38 and
39 are the remaining subreleases on both lines because they touch something
outside the campaign map; the other twelve are the beta alone.

**Mylae pushed on 2026-09-12 and the block is lifted.**
`2740b0b..187d9ed`, three commits, 7 files: the base44 package bump (`skip`),
the `map_features.tga` rewrite (**Phase 31**, whose scope it halved rather than
grew) and the names merge (**Phase 41**). The settlement-position validation and
the coloured overlay exports he described are in neither commit, so those are
still unseen - ask for the files rather than scoping from the sentence. Two
things to pass back: his new orphan-white-source check is an `error` and vanilla
trips it at image (175,14), and the `map_features_checker.py` he ported from
cannot open either installed map because both ship RLE TGAs.
The sync is accepted and the manifest filed: `mapFeaturesChecks.js` to Phase 31,
`MergeNamesModal.jsx` to Phase 41.
### ONE RELEASE LINE (from 2026-10-27)
Every cut is a **v2.x** uploaded `--latest` (latest **v2.4.11**, 2026-11-06),
carrying all of `master`. A mode still being tested is `beta:true` in
`web/js/core.js`, offered only once *Opt into beta features* is ticked at the
top of Settings. Since v2.5.0 no mode is: the Campaign Map editor and Armory
Studio (with the card maker) are on for everyone, and the toggle shows only the
Guided designer and the Lua tab. No flag is set at release time and
`__version__` is the 2.x number.

Until then there were **two lines**: a 2.x with the map (and from v2.4.6
Armory Studio) set `off:true` while building, and a date-named beta
pre-release with them on; the last of those was **beta 2026-10-20**. The
GitHub title is `M2 GUI-Kit V<X.Y.Z>`: hyphenated **GUI-Kit**, capital **V**;
copy the newest title's shape. The strict step-by-step is `RELEASE.md`.
### Phase status
| Phase | Status | Note |
|---|---|---|
| 120-127 - major VI, Lua scripts | in-progress | 120-124 and 126's buildings built 2026-11-15: `lua_cli.py run/undo/api/annotations`, a Lua 5.4 sandbox; units, modeldb, factions and buildings read; units (and clones), modeldb entries, building levels, mercenary pools, traits and ancillaries edited, one Log record per run; a preview is applied, compared and undone. Left: strings, 125 the app tab, the rest of 126, 127. Details under *Major VI* in `ROADMAP.md`. |
| 44 - the EDB's tree, checked | **done** | Closed 2026-09-20, committed, **cut** as v2.3.5 and beta 2026-09-20 (both lines - the EDB is not map work). Nine `@rule`-shaped rules in `buildings.py`, `mapcheck.py`'s shape down to the decorator and the `source` field, so M17 gets the EDB behind the same door without a translation layer. Five references that resolve or not (`tree.name_twice`, `no_levels`, `upgrade_unknown`, `convert_unknown`, `min_level_unknown`) all fatal and all finding **nothing** on either mod; three measured warnings (`free_level` 4, `instant_level` 1, `no_factions` 0 of 789 levels); one reshaped note (`second_entry`). **336 `building_present_min_level` references resolve both halves.** `tree_check(edb, line="")` rides in `/api/buildings/checks` rather than a route of its own. **Three refusals in `RULES_REFUSED`, and they are the phase**: two level-count ceilings a shipping mod is over, and his unreachable-level rule, which fires on 42 alternative-lines. Two collisions of my own found by the suite: `TREE_REFUSED` already existed (took `overview()` down) and `bldTreeToggle` already existed in `buildings.js`. `tests/test_buildings.py` +24 checks (12, 12b), `test_web_modules` 117/117. |
| M18 - the map in 3D | **done** | Closed 2026-09-20, committed, **not cut** (beta only - it is map work). Asked for outright, not rated. A **mode** on the campaign map (`⛰ 3D`, or `D`), not a second screen: `cm3Texture` composes the mesh's colour map in `cmapPaint`'s own order, so the 3D has no layer, opacity, season, gap or colouring controls of its own and cannot drift from the flat map. **One vertex per tile, no decimation** - his caps at 2048 steps because his heights are the raw `2W+1` TGA, ours arrive at `fit=tile` and `descr_terrain.txt` caps a map at 510x510 (248,370 vertices on DaC, 260,100 at the ceiling). **Sea is `mapvocab.is_sea_height` alone** where his rule is two, and the suite runs the JS against the Python on both installed maps: 74,365 tiles on DaC and 71,968 on ROCSS, agreeing tile for tile. Normals are a central difference over the height field, not accumulated over faces. **Two faults found by testing and both now guarded**: a bare `requestAnimationFrame` never resolves in a tab that is not being rendered, so the build hung forever with the message up (`cm3Yield` races it against a 120 ms timer); and `loseContext()` does not free a canvas to be drawn on again, so off-and-straight-back-on built a scene that never drew with a null-info-log shader failure (`cm3Stop` swaps the element for a `cloneNode(false)`). The mode is **not remembered between sessions** - it opens a WebGL context - but the height scale and the water plane are, and ride in `cmapLayerState`. Markers, labels and the tooltip stay on the flat map; all four are screen-space and have no place in a scene. New: `web/js/map3d.js`, the button and the `D` key, `cm3DropOrphan` beside `v3DropOrphan` in `applyMode`, the `.cm3card`/`.cm3msg` styles. `tests/test_map3d.py` 34/34, new; `tests/test_web_modules.py` 117/117. |
| the contributor's map editor | **merged** | `865c22f`, Demircan, 2026-09-20, 18 files and 870 insertions on the campaign map workspace. **Closes no open roadmap item** - it extends 17d, 17e, 20b, 20c, 22a/22b and 28a/28b/49/50, and adds character editing on the map, which was never tracked. Its region browser is **not** M10: that is an OSM backdrop and a region search together, three stars, and it is `Phase 25`. Branched from `4ca984e`, before both port commits, so those were rebased on top - clean, and nothing of ours was overwritten (it never touches `app.py`, `startup.py` or `build_release.py`). |
| 39 - the engine ceilings | **done** | Closed 2026-09-17, committed, **not cut** (both lines when a cut happens). `unittransfer/educeil.py`; `ceilings`/`roster_ceilings` on `edit.unit_detail`, a warning in `plan_edit` for a ceiling the edit crosses, `edCeilHtml`. **The scoped list was RTW's**; every checked number has an M2TW source, the RTW-only ones and the 20,000-face limit are not checked (DaC ships 30,252-face strat models). `too-many-units` in `modflags.CAP_FINDINGS`. `tests/test_educeil.py` 24/24. |
| 32c - six rules, one repair | **done** | Closed 2026-09-17, committed, **not cut** (beta only). `merc.unit_unknown`, `region_twice`, `region_unknown`, `religion_unknown` (factions too), `event_unknown` (through `event_sources`, or DaC's 61 script-set events would all be findings), `year_outside`; all warnings. Repair: `mcpKeepIn`, per pool, through `region_move`. Scoped counts did not hold (DaC 0 unknown units, not 2). `test_mercpools` 109/109, `test_mapcheck` 95/97 (timing bar, red before). |
| 32b - both directions, five gates | **done** | Closed 2026-09-17, committed, **not cut** (beta only). `mercpools.hire_view`/`gates`/`event_sources`/`faction_rows`/`campaign_years`; `GET /api/map/mercs`; `mapquery.info_merc_count`, `info_merc_any`, `merc:<unit>`; `web/js/mercs.js` as the Province tab's Mercenaries sub-tab, with edit/add/remove through 32a. Events traced to the script line that sets them (DaC `ND_BOH`, `campaign_script.txt` 10765). Fixed on the way: `faction egypt, spawned_on_event` lost its religion. `test_mercpools` 102/102, `test_web_modules` 112/112. |
| 32a - the pool as a record, one parser | **done** | Closed 2026-09-17, committed, **not cut** (beta only). `unittransfer/mercpools.py` owns `descr_mercenaries.txt`: `parse_unit` keeps all five fixed fields and six optionals with their character spans, `set_field` splices one value (a value set to itself is untouched, `0.10` included), six plan actions with a gate that refuses a save touching a record it did not name. `mapquery.parse_mercenaries` and `campfiles.parse_mercs`/`MercFile`/`set_regions`/`move_region` are calls into it. Found: `factions { }`, undocumented, on 41 of Fellowship's 51 lines - 32b has five gates. `GET /api/mercpools`, `POST /api/mercpools/plan\|apply`. `tests/test_mercpools.py` 73/73, new. |
| 38 - `descr_campaign_db.xml` | **done** | Closed 2026-09-17, committed, **not cut** (both lines when a cut happens). A Minor Files tab and a mode of its own, like Guilds. The form is typed off each tag's own attribute; `campdb.VOCAB` holds the fourteen tags the archive explains and nothing guessed, and the seven it prints whole are the only addable ones. Line scan and a splice between quotes, ElementTree as the gate on save. DaC 262 tags, Reforged 217, both round-trip with no findings; Reforged lacks the four piety tags; no vanilla copy on disk. `state.gu` now cleared on a mod switch. New: `unittransfer/campdb.py`, `GET /api/campdb`, `POST /api/campdb/plan\|apply`, `web/js/campdb.js`, `campdb` in `modfiles`. `tests/test_campdb.py` 50/50, new; `tests/test_web_modules.py` 105/105. |
| 50 - the defaults, and the stack off the column | **done** | Closed 2026-09-16, committed, **not cut** (beta only). Two requests about the state the screen opens in. The settlement names and the terrain textures now open ON (summer, gap **neutral**), each on `saved.x === undefined` so turning one off still sticks; the tooltip already did; a named view is untouched, because `mapviews.js` has its own fallbacks. `mapterrain.GAP_DEFAULT` deliberately stays `magenta` - the browser's opening habit and what an unasked request draws are two questions, and the browser sends `&gap=` on every fetch. The layer stack left the right column for **a button at the foot of the map and a panel over it** (`cmapLayPop`, `#cmLayPop`, count on the button): 20a's ruling standing, not repealed - the ten number keys still tick a layer with it shut, `s` opens it, Escape closes it after the pin and the selection, and it no longer costs the tab body 45% of the column or disappears when the column is collapsed. `tests/test_web_modules.py` 105/105 (was 92). |
| 29 + B4 - the strat model viewer | **done** | Closed 2026-09-12, committed, **released 2026-09-12** as v2.3.2 and beta 2026-09-12c. The scoping was wrong about the root and right about everything above it: the art is not in a `.pack`, it is loose beside the stub as `<name>.tga.dds`, and `cas.texture_path` took the zero-byte `.tga` because it existed. Fixed at all five levels. New: `cas._has_bytes`, `icons.ArtUnreadable`, `icons.fault`, `png_bytes(strict=)`, `/model_texture` 415, `factions.packs_beside`, `factions.no_file_note`, and in `viewer3d.js` `uCutout`, `v3Degenerate`, `v3AskWhy`, `v3TexFault`, `v3FaultRows`. `tests/test_stratart.py` (40). |
| 49 - two strips, the colours left, one place for models | **done** | Closed 2026-09-16, committed, **released 2026-09-16** as v2.3.3 and beta 2026-09-16 (both lines: the Models Editor half is outside the map). Asked for directly off a screenshot of Mylae's screen. **28a's strip was half the shape** - it grouped sixteen panels behind six tabs and then stacked each group down one scroll, and Province was seven panels deep. `CMAP_TABS` is two levels now and every panel is still in the DOM with its own state. **Choosing a sub-tab presses that panel's own toggle** (`open: {fn, at}`), once and only when it is shut; nothing is read until the tab is chosen, so load is unchanged and the validator does not run itself. The palette left the right column for **a dock on the left of the stage**, present only while the brush is armed, and the target layer left 28b's toolbar `<select>` for **eight buttons on top of the colours they change**. BMDB + Sprites is the **Models Editor**: the Strat map tab gained the BMDB browser's own 3D panel (**206 of DaC's 237 entries ship a mesh to point it at**) and 16k's model browser moved here off the map screen, which is the half that matters - a settlement is in no entry at all, and **DaC declares 237 entries and ships 926 model files**. **One shipped defect found on the way**: a docked viewer whose host the next screen wrote over was never stopped, true of the BMDB panel since it was built - `v3DropOrphan`, once from `applyMode`. New: `cmapSubs`, `cmapTabPanels`, `cmapSubId`, `cmapSubOf`, `cmapSubsHtml`, `cmapSub`, `cmapSubOpen` and `m.sub` in `cmapLayerState`; `cpaintChosenHtml`, `cpaintLayerTogHtml`, `cpaintDockHtml`, `cpaintDockPaint` and `#cmPalCol` (`cpaintTargetHtml` is gone); `stmPrev*` and `StratEntry.viewable` with `meshes` on every entry row; `v3DropOrphan`; `stratview.js` rewritten around `#cmodBrowse`. `tests/test_web_modules.py` 92/92 (was 86). |
| 37a - T7, the spawn export | **done** | Closed 2026-09-16, committed, **not cut** (beta only). A read-only scan of the campaign script, which 19b refuses to WRITE and this does not: the refusal is untouched. **DaC's imperial campaign scripts 1,324 spawns - 1,317 armies, 3,822 units - against the 305 characters `descr_strat.txt` places**, so four fifths of what it puts on the map was invisible here; Shattered Alliances is another 1,131, Reforged's Fellowship 98. The markers layer gains `spawn` as its eighth category and it is **the only one that opens OFF**, because it quadruples what is drawn. **Every one of the 2,510 `spawn_army` blocks carries a coordinate.** The reading is validated through `province_at`: 1,322 of 1,324 in a named province with both misses admirals, 1,127 of 1,131 on the other campaign, and **all 3,822 DaC unit names in its EDU**. That join found the parse bug: a `character` line is comma-separated and a `unit` line is not (4,253 lines, no commas), and six DaC lines carry `soldiers` as an attribute, so stopping at `exp` alone produced exactly the six dead references the join reported. Three unresolved states are modelled - at sea, on an undeclared colour (2 on Shattered Alliances), off the map - and **a spawn with no coordinate is not resolved at all**, which a test caught being counted as a spawn at sea at (0,0). Reforged's Fellowship is counted and not judged: 45 of 98 spawns on sea tiles with a land character, 247 of 431 unit names not in its own EDU. New: `unittransfer/spawns.py`, the `spawn` category in `marker_view`, `GET /api/map/spawns`, `POST /api/map/spawn_export` (a CSV to the cache folder, because 16g's TGA export is right for a picture and useless for 1,324 rows), and in `campmark.js` the category, the hollow ring and the tooltip that ends in the file line. `tests/test_spawns.py` 41/41, new. Seven suites green; `test_campmap` 108/112 and `test_campstrat` 96/100 are DaC-build numbers, identical on a stashed tree. |
| 36 - D1, change a region's colour | **done** | Closed 2026-09-16, committed, **not cut** (beta only). **The write-up's premise is withdrawn: a recolour does not renumber.** A region ID is the order a colour is first met in a row-major scan, so it is a fact about where the pixels are, and a recolour moves none - measured at **0 IDs moved** on both mods, recolouring the first region in the scan and a middle one, and 0 again off disk after a real save. The panel therefore says nothing renumbers rather than showing what does, because 16e and 24 both warn that they DO and a reader will assume this one does. **The merge is the case that renumbers and it is refused**: another province's colour moves 51 IDs on DaC and takes `Celebrant_Province` off the map. **Every tile of the colour, not a bucket** - 8 of DaC's 200 and 10 of Reforged's 199 regions are not one blob, and a bucket from Forodwaith's anchor would leave 13,912 of its 40,995 tiles behind in a colour no record declares. **One defect, found by the guard refusing its own save**: `_emptied` reads declared colours against painted ones, and mid-recolour those disagree by design; it now reads the pending record change for that one province and judges every other as before. **141 live numeric region references measured on DaC** (76 ancillaries, 62 traits, 3 campaign_script) and 3 on Reforged, which is what the create and delete warnings are about and had never been counted. New: `campaint.region_tiles`, `recolour_faults`, `recolour`, `cancel_recolour`, `_plan_recolour`, `_emptied(recolour=)`, `sess.recolour`, `_stroke_over` (lifted whole out of `paint`); the `rgb` slot on `campmap.render_block` (`plan_region` goes on refusing that edit); `POST /api/map/recolour|_cancel`; `web/js/recolour.js`, `#cmRecolour`, the Change colour button on the Colour row. `tests/test_recolour.py` 47/47, new. Eight suites green; `test_campmap` 108/112 pre-existing; `test_mapcheck`'s only red is the timing bar and a stashed tree fails it harder. |
| 35 - rebels right in place | **done** | Closed 2026-09-16, committed, **not cut** (beta only). New: `unittransfer/rebelpools.py` (`read_rebels`, `assignments`, `view`, `plan`, `apply`, `RebelPlan`, `REBELS_REL`, `BY_REGION`, `BY_CATEGORY`), `GET /api/map/rebels`, `POST /api/map/rebel_plan|_apply`, `web/js/rebels.js`, `#cmRebels` in the Province tab, the `.reblist` styles. **Three of the four things the scoping called missing already existed** - the unit list is the Minor Files rebel form's and is already joined to the EDU, the province end is `cmPick`'s `rebels` box, and the highlight is `info_rebels`' own group filter (38 groups on DaC). What landed is the reverse join and bulk assignment. **No `mapcheck` rule and no repair, deliberately**: nothing dangles on either mod and not one of the 248 `unit` lines names a unit the EDU lacks, so there is nothing for a validator to find and a wrong assignment is a valid one somebody did not mean. **The finding is `chance`** - Reforged sets `chance 0` on all 27 blocks its provinces name, so all 199 of its provinces point at a faction that never spawns, while DaC uses it for `No_Rebels` alone (9 provinces); a rule would be wrong 208 times, so the number goes on every row instead. **Three blocks no province names are not orphans** - one per non-`peasant_revolt` category, spawned by category - and after that exemption DaC has two real ones, `Ent_Rebels` and `Saralainn_Rebels`. **One defect in shipped work, led with**: `plan_region`/`apply_region` read and wrote the BASE `descr_regions.txt` whatever campaign was on screen, though `CampaignMap` reads the campaign's own copy and the delete beside it honours 22c; Reforged's Fellowship ships its own and **the two differ in eleven records**. Its other half: only `base/map.rwm` was deleted and Fellowship ships its own, 14 KB apart. New for that: `campmap.RWM_NAME`, `campmap.regions_rel`, `campmap.stale_rwm`, a `cm` argument on `plan_region`, and the campaign in `cmapSave`'s body. `tests/test_rebelpools.py` 68/68, new. Ten other suites green; `test_campmap` 108/112 with the same four DaC-number failures a stashed tree gives. |
| 41 - merge one faction's name pool | **done** | Closed 2026-09-15, committed, **not cut** (both lines when a cut happens). `merge_section` / `merge_names` / `merge_block` in `minorfiles.py`, with `merge` and `dedupe` as actions behind the module's own plan/apply. Three of Mylae's corrected, each a check: `present` is 0 whenever dedupe is off because nothing was skipped; merging nothing is refused and names the dedupe button; `settlements` is carried rather than dropped. **And the phase could not run its own suite**: `test_minorfiles` had been dying in the sweep on `Owaib Cyfeiliog`, invisible because stderr and buffered stdout interleave. `render_names` refused any name with a space and **2,513 of 34,923 names have one** (45% of all surnames, plus 90 characters and 10 women - `al Adid`, `Arigh Boke`, `Yax Kuk Mo`, `Hywel Dda`), so **58 factions across two mods could not be saved at all**. Replaced by the one real constraint in `name_fault`: a name may not BE a section keyword. The first draft relaxed it for `surnames` alone and was wrong the same way one size smaller. New: `name_fault`, `merge_section`, `merge_names`, `merge_block`, `_plan_merge`, `MinorPlan.merge`, `mfMergeOpen` and the two buttons in `minorfiles.js`, `.modal.mgwide`. `tests/test_minorfiles.py` 221/224 (was 153 green with a crash). **The three left were handed on and are done** (2026-09-15): `localised_name` is what fixes `resource_tag` for `camels`, `elephants` and `dogs`, which are keyed singular and had been showing no name at all in every mod; Kingdoms' three extra resources are dead in their own mod, which strengthens the edit-only refusal rather than disproving it. 225/225. |
| 30 - a missing texture without the pink | **done** | Closed 2026-09-15, committed, **not cut** (beta only). New: `mapterrain.GAP_FILLS`/`GAP_DEFAULT`, a `gap` argument on `composite` and `png`, `gap_fills`/`gap_default` on `view`, `&gap=` and `|gap|<name>` in the disk-cache token on `/api/map/terrain` plus an `X-Map-Gap` header, `CMAP_GAPS`/`CMAP_GAP_LABELS` and `cmapTerrainGap` in `campmap.js`, `terrain_gap` in `cmapLayerState` and in every named view. **The write-up's premise is withdrawn**: `vanilla_kingdoms_uncompromised` ships no texture folder at all, so 159,855 tiles - all its land, 57.6% of the map - are a gap, which is the report. The thirty rows that blamed the aerial file are one row that names the folder. `test_mapterrain` 84/84 (was 72/73, and the one red was that mod), `test_web_modules` 75/75 (was 66). |
| 34 - a climate is a slot, not a thirteenth name | **done** | Closed 2026-09-15, committed, **not cut** (beta only). New: `unittransfer/climatenew.py` (`lookup_names`, `lookup_state`, `geography`, `climate_tiles`, `slots`, `ground_keys`, `donors`, `climate_block`, `write_climates`, `aerial_block`, `write_aerial`, `write_lookup`, `ClimatePlan`, `plan`, `apply`, `view`, `VANILLA_ORDER`, `SPARE`, `GEOG_SETTINGS`), `GET /api/map/climates`, `POST /api/map/climate_plan|_apply`, `web/js/climates.js`, `#cmClim` in the Paint tab, the `.cclslots` grid. **The scoping was right about the files and wrong about the operation**: its tutorial's own thread withdraws the how-to eighteen posts later, and **all four installed mods declare exactly the twelve climates the engine ships, in the engine's order, and not one added a thirteenth**. Divide and Conquer has a custom 248,370-tile map and took `unused1` (18,970 tiles, "Harondor") and `unused2` (192, "Lorien") over instead; Reforged did the same at 5,466 and 182. `descr_geography_new.txt` is the ceiling and Vanilla Redux is the one mod shipping the readable copy: fifteen top-level blocks, three settings and **twelve climates**. So a take-over is offered first and a new name second, as a warning rather than a refusal. Four writes and **`map_climates.tga` is not one of them** - painting stays the brush's (28b). Three facts the write-up lacked: the lookup file is **already wrong in the wild and it is the tutorial's fault** (its step 4 prints `volcanic`, its step 3 does not; Reforged and Vanilla Redux ship exactly that), a take-over **strands** the tiles its old colour is on, and the ground types in a new block are the mod's own (16 on three mods, 17 on Vanilla Redux with `impassable_shrouded`). **One defect found on the way, in `mapvocab`**: its climate-block regex dropped any block whose header carried a trailing comment, so a declared climate read as undeclared - harmless until now because `climatenew`'s own finder skips the comment, which would have made the panel offer to add a climate that was already there and then overwrite it. All four mods read identically before and after. `tests/test_climatenew.py` 110/110, new. Every other suite touched is green and the two that are not - `test_campmap` 143/148, `test_mapcheck` 104/105 - carry their pre-existing failures and no others, confirmed against a stashed tree. |
| 33 - T10, G2 and G4 in one session | **done** | Closed 2026-09-15, committed, **not cut** (beta only). New: `cmapCopyText`/`cmapCopyTile` and the `c` key, `mapquery.set_music_region`/`music_view`, `campfiles._plan_music` and a fourth `what`, `namekeys.ROW_WHAT` and a legion row in `region_names`, `cmapMusicHtml`/`Set`/`Save` and `CMAP_NAME_ROWS` in `campmap.js`, `out["music"]` on the region route. Measured: the copy form is vanilla's own `x 109, y 147` and it is the game y; a music move changes exactly two lines; 58 provinces of `vanilla_kingdoms_uncompromised` are under two music types and 2 of Vanilla Redux are named twice inside one; DaC writes 199 legion lines of which only 80 name their own record, and 115 of its 116 distinct legion keys have a names line - the one that does not is `Thorenhad_Province` on `Suduri_Province`. `test_web_modules` 66/66, `test_campfiles` 101/101, `test_mapquery` 118/118. |
| 28b - the toolbar over the canvas, and a steady tooltip | **done** | Closed 2026-09-15, committed, **not cut** (beta only). `.cmbar` is two rows; `#cmPaintBar` carries the arm button, the five tools, the size and shape and the target layer, and the panel keeps the palette, the wizard, undo/redo and the save. New: `cpaintBarHtml`, `cpaintBarPaint`, `cpaintSizeHtml`, `cpaintWaterHtml`, `cpaintToolName`, `cpaintRowOpen`, `cpaintRowToggle`, `cpaintWireIn` (was `cpaintWire`), `CMAP_TIP_MARKS`, `paint_row` in `cmapLayerState`. The tooltip's frame is fixed on all five counts - the fifth, `.count` at 11px under `align-items:baseline`, was not in the write-up and was the last pixel. Six probes: same 320px width, same 246px height, same ten row positions. `tests/test_web_modules.py` 54/54 (was 34). |
| 28a - the strip, and the groups behind it | **done** | Closed 2026-09-15, committed, **not cut** (beta only). `CMAP_TABS` groups sixteen panels behind six tabs with Validate one of them; `#cmLayers` is in none and the suite says so. New in `campmap.js`: `CMAP_TABS`, `CMAP_SIDE_CLASS`, `CMAP_SIDE_KEY`, `cmapTabOf`, `cmapTabsHtml`, `cmapTabBadge`, `cmapRailHtml`, `cmapTab`, `cmapSurface`, `cmapSidePaint`, `cmapSideCollapse`, `cmapWireSplit`; `tab`, `side_hid` and `side_px` in `cmapLayerState`, so a named view carries them and `cmapResetView` puts them back. The drag is `splitInstall`'s, a third caller. **Three things the scoping did not have:** the layer stack has to be capped (794px on DaC would take the whole column), `.cmside.wide` and an inline drag width cannot both size it (`edPrevMin`'s problem again), and "switched to, once" means once per map rather than once per manual pick. `tests/test_web_modules.py` 34/34 (was 22). |
| 43 - playable, unlockable, not playable | **done** | Closed 2026-09-15, committed, **not cut** (beta only). **Nearly all of it was already built** - 16j shipped the roster writer (`what="rosters"`, `_roster_splice`, `roster_block`) and `cjRoster` has been the three-way radio per faction all along; the write-up's "missing four times over" was four correct guards in `stratcamp`, `stratchar`, `stratedit` and `regiondel`, and `_guard` already exempts `rosters`, `create` and `delete`. What landed is the refusal: `camp.no_playable` is fatal **when the save is what empties the list**, via a third `before` argument to `check_rosters`; passed nothing, which is the read path, it stays a warning, because a flat fatal would trap a campaign that already had no playable faction on the one screen that repairs it. Six campaigns measured, all with at least one playable. `tests/test_stratcamp.py` 114/115, the one failure being Vanilla Redux's unread `random_persona_weights` header word, red before this phase. |
| 42 - the art a clone does not get | **done** | Closed 2026-09-14, committed, **not cut** (both lines when a cut happens). The copier was never at fault and the re-measurement held; what was missing was a sentence. `ART_PLACES` is the nine places a faction's art lives, `art_gaps` names every one the clone came away from empty-handed with one of four reasons - the donor has none either, the destination already exists, a longer-named faction owns the name, the mod has no such folder. The old whole-scan warning fires only when the scan is completely empty, which on a real mod it never is. **121 donor slots swept over four mods: 253 empty places, 50 clean donors, and all 253 the same reason.** Not one of Reforged's 30 factions fills every place; `vanilla_kingdoms_uncompromised` is worst at 146. The scoping was wrong about one fact: Reforged's `fe_symbols_80` is **empty**, and the 17 vanilla-named files in it are DaC's. New: `ArtPlace`, `ART_PLACES`, `art_gaps`, `_asset_hits(skips=)`, `ClonePlan.art`, `payload()["art_gaps"]`, the `.fcgap` rows in `factions.js` and the places named in the apply confirm. `tests/test_factionclone.py` 74/74 (was 64), `tests/test_factionclone_apply.py` 39/39 (was 30). **Open:** the reporter's own mod is still unknown, so the end-to-end reproduction against the report itself was not done. |
| 31 - two river rules and a ford in the sea | **done** | Closed 2026-09-13, committed, **not cut** (beta only). Three rules and one repair: `river.fourway` (river on all four sides), `river.no_source` (a four-connected component with no white source), `feature.ford_in_sea` (own altitude sea **and** four neighbours sea - the second half the scoping did not have, and without it the message and the repair are not true). All three find **nothing on any of the five installed maps**, which is what they are for. `ford_none` is the one repair with a safe answer; the other two need the map author's intent or `map_heights.tga`, and both refusals are written into `FIXES`. New: `_r_river_fourway`, `_r_river_no_source`, `_r_ford_in_sea`, `_plan_fords`, `FIXES["ford_none"]`. The three existing river fixtures painted sourceless courses and now paint their source. No web change - the panel is data-driven off `RULES` and `rep.fixes`. `tests/test_mapcheck.py` 104/105. |
| 40 - the new province the engine cannot read | **done** | Closed 2026-09-13, committed, **not cut** (both lines when a cut happens). Four defects, one of them the scoped one. `campaint.new_record_lines` and `campmap.render_block` both produced the eight-line record, the second by dropping the line when the last resource was cleared; both write `none` now, which is what vanilla writes on 18 of 112, Vanilla Redux on 78 of 252 and `vanilla_kingdoms_uncompromised` on all 853. `none` read as a resource name was 931 false findings across two mods. And the indent reading lost DaC's ` Erebor_Province` to a stray leading space - **200 regions read as 199**, 517 painted tiles declared nowhere, and its settlement marker written into the source and a test as DaC's one orphan. New: `campmap.file_shape`, `campmap._resplit_runs`, `check_record(rec, vocab, shape)`, a `parse_block` retry for an indented name line. The inferred engine crash is **withdrawn**: DaC ships a short record and plays. `tests/test_campaint.py` 4c and 4d (185), `tests/test_campmap.py` 1 (+7), `tests/test_campedit.py` (139). |
| 28-43 - the rest of the 2026-09-12 review | **done** | Both blocks closed 2026-09-17: block one with 38, block two with 32a, 32b, 32c and 39. Each has its own row above and its write-up in `ROADMAP.md`. |
| 44-48 - the pass over Mylae's non-map screens | **scoped** | Six sessions, added 2026-09-13 at the user's request, in neither block and every one a subrelease on both lines. 44 the EDB's tree checked (his is the one validator he has and we do not), 45 the `hidden_resources` line, 46 cultures on a mode of its own with a four-tab form and the faction form on the same strip, 47a the six `export_descr_sounds_*` files on `sounds.py`'s own parser, 47b the 32 `descr_sounds_*` scripts on a grammar nothing here reads, 48 add and remove on the strings screen. Two of the seven things asked for produced no phase and a measurement instead: his traits and ancillaries have not moved since 2026-03-27, and his `.strings.bin` codec is wrong where ours is right. |
| 24 - Make and unmake | done | Closed 2026-09-12, committed, **released 2026-09-12**. Closes G1, M15 and the roadmap. Deleting a province, with its land going whole to a neighbour it borders and its name coming out of every file 19b measured - and the campaign script listed, never written, for the reason a rename gives. Making a campaign, as a copy of one that works minus the compiled map, with its own header and its own menu keys. New: `unittransfer/regiondel.py` (`heirs`, `campaigns_reading`, `standing_on`, `plan`, `apply`, `view`), `unittransfer/campnew.py` (`sources`, `plan`, `apply`, `view`), `mapquery.drop_music_region`, `renames.mentions`, `campfiles.write_descriptions`, `GET /api/map/region_delete`, `POST /api/map/region_delete_plan\|_apply`, `GET /api/campnew`, `POST /api/campnew/plan\|apply`, `web/js/regiondel.js`, `web/js/campnew.js`. `tests/test_regiondel.py` (62), `tests/test_campnew.py` (52). |
| B2-B3 - from the beta | scoped, unscheduled | Delete a settlement and move one between mods; one-file insert and export. B4 went out inside 29. |
| 25-27 | scoped, unscheduled | OSM backdrop, map resize, layer generators. |
| 16-21 | done | 16-20a published on the beta line; 20b onward committed and uncut. The 3.0.0 and 3.1.0 numbers are still unassigned to a cut. |
| 16-23 | done | Every write-up is in `ROADMAP_ARCHIVE.md`. 16-20a published on the beta line; everything from 20b to 24 went out in the 2026-09-12 cut. |
### In-progress detail

2026-10-14: the `.cas` writer's follow-up (an edited 3.02 version kept as a float32, materials kept in order across more than one chunk) committed; `tests.test_cas_writer` 13 pass.
**Clean.** Nothing is mid-flight.

**34's own re-run is worth keeping as a method note.** The first sweep put
`test_mapcheck` at 103/105 and the extra red was *the whole rule set runs in
1085 ms, under the one-second bar* - a timing check, failed because the dev
server and a browser were running beside the suite while the phase was being
verified in the preview. Stopped, it is 804 and 817 ms over two runs and the
suite is 104/105, which is the number this file already had. **A stashed tree
gave the same 104/105 and the same single failure by name**, so nothing
regressed. The lesson is the one 41 left about buffered output, one layer up:
a red that is a *measurement* has to be re-measured on a quiet machine before it
is read as a change.

**Phase 41's suite is 221/224 and the three left are the resources tab's, not
41's** - see its row below. It is worth knowing WHY they were invisible until
now: `test_minorfiles` crashed partway through the real-mod sweep, and because
stderr is unbuffered while stdout is not, the traceback landed in the middle of
the output instead of at the end. A suite that dies mid-sweep looks exactly like
a suite with one failing check. **When a suite's pass count is missing from its
last line, it did not finish** - that line is the only reliable sign.

**Phase 42's own suites are green and were measured both ways**:
`test_factionclone` 74/74 against 64 on the stashed tree,
`test_factionclone_apply` 39/39 against 30, `test_factionaudit` 56/56,
`test_renames`, `test_startup` and `test_parsers` all green. `test_factions` is
87/88 and its one failure is *not one of the 121 loading_logo files is
unpacked*, which is a fact about the installed mods: `loading_screen` is one of
the three roots `ART_ROOTS` deliberately excludes, so 42 cannot have touched it.

**The 103-suite sweep of 2026-09-14 got through 87 - 73 green, 14 failing - and
is not to be trusted as it stands.** The shape is at least not alarming: the
2026-09-13 baseline was 85 green and 18 failing of 103, and the fourteen here
are the same families, so nothing cascaded. It was run in the background while Phase 41 was being written, so
every suite it reached after that started - `test_minorfiles` above all - was
measured against a tree that was moving underneath it. It also *speculated*
that `test_edbvocab`, `test_mapquery`, `test_minorfiles` and `test_namekeys`
might be Phase 42's doing; none of the four so much as imports `factionclone`,
and 42 touched nothing outside `factionclone.py`, `factions.js` and
`index.html`. **Re-run the full set clean before believing any of it.**

**All 103 suites run one at a time on 2026-09-13 after the Vanilla Redux fixes:
85 fully green, 18 failing.** Every one of those 18 was captured against a
stashed tree in the same session and the failing check **names are identical**
before and after - the one textual difference anywhere is a millisecond count
inside `test_mapterrain`'s failure line. Nothing regressed.
`test_campmap` is 136/141 against 131/136 stashed: the same five DaC-number
failures, plus the five checks of the new section 6b.
`test_parsers` gained 18 and stays green.

**Two things worth knowing about that run.** `Vanilla_Redux` and
`vanilla_kingdoms_uncompromised` are both **marked M2EX** in `config/settings.json`
as of 12:15 on 2026-09-13, which changes how many checks run - a refused mod
skips its section - so the scores are not comparable with the 2026-09-12
numbers further down. And `test_images`, `test_startup` and `test_mapcheck`
each threw `PermissionError: [WinError 10013]` once, on binding a socket; all
three are green on a re-run. It is the machine, not the suite.

**The 2026-09-12 line below - "98 of 103 passed" - was already stale before the
M2EX fix, and the reason is worth keeping.** `vanilla_kingdoms_uncompromised`
is installed, and **six suites tracebacked the moment they reached it**:
`test_campedit`, `test_campaint`, `test_campview`, `test_mapquery`,
`test_regiondel`, `test_stratobj`. All six were confirmed against a stashed
tree, so none of it was the fix - the same `MapError` out of the same line, in
the old wording. The cause underneath was one mistake made six times: **the
skip guard was on `CampaignMap(mod)`, which is lazy and has never refused
anything.** Every refusal those guards were written for comes out of `.index`,
which is read much further down. The guard is now the read in all six, each
one placed where the section actually needs the index - `test_campedit` keeps
its text half running, because (a) and (b) need no index and are the checks
such a file is most worth running.

`test_campview` is the one that is not a guard: `campmap.view` **degrades
rather than raising**, so a map it cannot index comes back as a manifest with
an empty region table. The suite asserted that never happens. It now asserts
what the degraded manifest is for - that its findings say why - and skips the
rest of that mod.

**Three of those six also redirect `config.SETTINGS_PATH` to a temp config
partway through the file** (`test_mapquery`, `test_regiondel`,
`test_stratobj`), which means every mod reads as **unmarked** on that side of
the file whatever `settings.json` says. Each now says so in a comment beside
its guard. It is why marking a mod as M2EX does not make those three read its
map, and it is not a defect - the save test wants a clean config.

**The twelve map suites, run one at a time on 2026-09-13 after the fix, with
no mod marked beyond the one that already was:** no tracebacks anywhere.
`test_campaint` 152/152, `test_campaignmap` 31/31, `test_mapquery` 109/109,
`test_regiondel` 62/62, `test_maplayers` 46/46, `test_campnew` 55/55,
`test_stratobj` 65/65, `test_campfiles` 86/86 all pass. `test_campmap` 102/106
and `test_campview` 58/61 are the documented DaC numbers below. `test_mapcheck`
89/90 is `every finding carries a place to go and look`, which fails the same
way on a stashed tree and has nothing to do with this.

**`replace_record` was eating a blank line per save, and that is fixed**
(2026-09-13, the session after the one that found it). It popped every trailing
blank line off the replacement block while still replacing the record's **whole
span** - and a span runs to the line before the next record's header, so it
includes the blank separator. `vanilla_kingdoms_uncompromised`'s
`descr_regions.txt` puts a blank line after every record, so **all 853 of 853
lost a line when edited**, and a **no-op save reported a change and wrote a
shortened file**, because `plan_region` decides there is nothing to do by
comparing `replace_record`'s output against the file. DaC and Reforged write
their records back to back, which is why the pop never had anything to do.

**What the pop was really carrying is the delete.**
`regiondel` removes a record by handing in `""`, and `_split_lines("\n")` is one
empty line rather than none - so without the pop a delete left a blank line
where the record had been. That is the case, so that is the test now: a block
with nothing but blank space in it takes the whole span out, and anything else
is spliced verbatim. The span itself is untouched; `record_text` is documented
to hand out the comments and blank lines a record carries and that is still
true.

Checked over every record of all three installed maps, not just the two the
suite samples: 1,251 records re-render byte-exact, put back unchanged return the
file's own bytes, and change exactly one line when one field is edited; a delete
still drops the whole span. On the mod itself a no-op save on
`Riba_Raudones_province` now answers **"nothing to change"** and writes nothing.
`tests/test_campedit.py` section 3 has the regression, on a three-record file
written there rather than on an installed mod - it fails on the old code with no
mod present at all.

**All 103 suites were run one at a time after 29 and 98 passed** (2026-09-12).
The five that did not are the four documented DaC suites below, each on its
documented number, plus `test_mapcheck`'s timing bar, which failed at 1,505 and
1,491 ms inside the batch and passes idle at 821, 666 and 165 - exactly the
behaviour that section describes. `test_campstrat` was also re-run against a
stashed tree to confirm its three failures are the mod and not this phase; they
are. `tests/test_stratart.py` is new (40) and covers all five levels of 29 plus
B4.

**The one-second bar in `test_mapcheck` has less headroom than it did.** 23a's
rule put it at about 630 ms on DaC and 23b's second season at about 740. Idle on
2026-09-12 it measures **659 ms on DaC and 329 on Reforged**; in the middle of a
102-suite batch with a graph rebuild running it measured **1,484 and 1,215** and
failed both checks. It is the load that moves it, not the rule - re-run it alone
and idle before believing a failure, and expect it to fail inside a full run.

**Four suites fail the same way on a clean `master`** - hard-coded Divide and
Conquer numbers (77 port pixels, 13,153 newlines, 305 characters, 73,904 sea
tiles) against an installed DaC that is a different build: `test_campmap`,
`test_campstrat`, `test_campview`, `test_stratchar`. Stash and re-run before
believing one of them.

**And a suite that walks the installed mods meets a third map now**, which is
neither DaC nor Reforged and is inside neither's assumptions: 823x337, 856
region colours, blank lines between the records of its `descr_regions.txt`, 7
port pixels the dock rule cannot decide, and religion totals of 95 and 99. A
check written as "every installed mod does X" is a claim about the installed
set, so read a new failure as the mod before reading it as the tool - and a map
this one cannot read is a **skip with its reason printed**, never a traceback.

**Three suites need node**: `tests/test_maplayers.py` (20a),
`tests/test_mapgo.py` (20b) and `tests/test_maplabels.py` (20c). Without node on
PATH each prints a skip line and its Python half still runs.

**Two suites bind a socket and can collide inside a back-to-back run**
(`test_buildings_http`, `test_viewer3d_http`, `WinError 10013`), and **two
one-second timing bars are load-sensitive** (`test_mapcheck`'s rule-set bar,
`test_mapquery`'s warm fact-table bar). Re-run any of the four alone and idle
before believing it.

The other standing trap: the suite leaks `ut_*` temp directories into `%TEMP%`.
And **never `git stash` while a suite is running in the background** - it pulls
the edits out from under it (21 did it once; see the archive).
### Upstream
**2026-12-24: compared at `43a21a4` (2026-12-21), nothing ported.** What is worth taking is Phase 143 in `ROADMAP.md` (143a-143f, not started). The reviewed SHA stays cbf962b, and the 284 commits since are not triaged in the manifest: `upstream_sync.py sync` files them, with 41 new files (mounts, Scenery Studio, tests) to sort by hand.

**2026-11-16, on the user's word ("look at mylaes tool ... start porting them"):** fetched to **09ab33e** (2026-11-15), 188 commits and 352 files past cbf962b; `upstream_sync.py sync` filed the 251 new files by path and the five under `tests/` were skipped by hand (his Node harness). Two things ported, both credited to Mylae in their docstrings and the manifest notes: (1) **the diplomacy check**, his `validateCampaignDiplomacy` / `diplomacyRelationRules` / `clientStateRules`, as `unittransfer/diplocheck.py` and five validator rules (`strat.diplomacy_faction`, `strat.diplomacy_word`, `strat.diplomacy_contradiction`, `strat.standing_range`, `strat.subject_chain`; `tests/test_diplocheck`, 25). protectorate_of and client_of are M2EX's, refused on a mod not marked M2EX; client_of warns without `client_status_enable true` in descr_ex.txt. His "missing reverse declaration" is left out: one allied_to or at_war_with line sets both sides. Clean on vanilla, the four Kingdoms campaigns and DaC. (2) **the clone's era lines**, his 2026-11-05 ownership fix: Faction clone's EDU job joins `era <n>` lines as it joins `ownership` (on DaC a clone of Poland gains 120 era lines it used to miss, so it had no units in custom battle). The reviewed SHA stays cbf962b, since the rest of the range was triaged by path, not read. Then, on the user's "sure do both": (3) **his river Auto-Fix** (`map/rivers/*`) as `unittransfer/riverfix.py` and the validator fix `river_repair`, offered on river.rejoin, river.diagonal, river.isolated and river.no_source (`FIXES[...]["also"]` lets one fix answer several rules): bridges a corner-only tile, thins blocks and opens loops without moving a course's ends, sources or fords, clears a lone tile, and puts a source at the inland end of a sourceless course. Narrower than his: only what the rules report changes (vanilla: its one lone tile; Teutonic: one corner join; DaC and the rest: nothing). `tests/test_riverfix` (20) and four plan/write/Undo round trips in test_mapcheck. (4) **his bulk victory fill** as `winconds` action `fill` and the Winning tab's *Fill every faction from the map*: take_regions = settlements at the start x 5 (short x 3), both hold lines the capital (first settlement), outlive kept; landless factions and the rebels untouched, no record added (test_stratcamp 4c). Then, on "fix the hold_regions bug and port the standings": (5) **hold_regions read as the game reads it**: a name is a province or its settlement, a number after it is the turns to hold it (`hold_regions Cairo 30 Constantinople 10`); `winconds.check_record` stopped calling those unknown (Crusades had about 10 false fatals per faction, all four Kingdoms campaigns now 0), the map's "in whose win conditions" filter counts a settlement name, and the fill writes the capital the way the file names what it holds. Also: saving one slot no longer drops an empty `hold_regions` line nobody touched (Americas' Spain), which was test_stratcamp's long-failing wins_apply check. (6) **his standings rule** (`diplomacyStandings.js`) as `unittransfer/standcalc.py` and the `standings_all` save, the Diplomacy tab's *Update every faction's standings*: per pair, same/different religion +/-0.15, culture +/-0.10, allied +0.20, at war -0.50 (weights editable), clamped, from zero or added on; a protectorate or client counts as allied, the rebels keep theirs, a pair at 0 with no cell is not written. Every row through `standings_rows` in one splice (1 s on DaC); every changed line must be a faction_standings line. `tests/test_standcalc` (12), test_stratcamp 4. The Kingdoms campaigns have no loose descr_sm_factions.txt, so there only the relationship points apply (said in the plan). Then, on "go on": (7) **his HydroRIVERS import** (`newmap/hydrorivers/*`) as `unittransfer/hydrorivers.py`: the user's downloaded regional shapefile (ZIP, loose .shp/.dbf or their folder), read as a stream so a continent costs no memory, reaches of Strahler order N and up plus everything below them, each turned to run downstream by its neighbours; they go through `mapgen.draw_features` in place of OSM's waterways (the Features card's *Rivers from: a HydroRIVERS file*, with a Browse button and the order; the card no longer greys out with OSM off, since the file needs no internet, and cliffs and volcanoes then come from OSM only when it is on). `tests/test_hydrorivers` (11, a shapefile written by `tests/_shp.py`), test_mapgen 4a (drawn, validator clean, order-1 river left out, Undo). Not real data: no HydroRIVERS file is on this machine, so the first real run is the user's. His Geofabrik local-OSM packs and his WorldCover/bbox tweaks are not ported; his RGB(0,0,x) water rule we already had (`mapvocab.is_sea_height`). Still unread: his new Armory (`units/armory/*`).

Reference tool reviewed SHA **cbf962b** (2026-09-25, a package bump since 6f975d2; his New Map Editor unchanged since 25 and 27 read it, and ported whole in Phase 87). Before that **6f975d2** (2026-09-24, two `skip` files since 439aa9b; the three OSM files are ported in Phase 25). Before that, **439aa9b** (2026-09-17), accepted after the diff
was read: **34 commits, 49 files**, against three at the last review. The
manifest is **342 files, none untriaged** - 30 new records were classified by
hand in this pass, including five he pushed while it was being written.

**Two halves, opposite directions.** The asset half is our own `cas.py` and
`mesh.py` transliterated into `m2CasCodec.js` and `m2MeshCodec.js` - same
constant names, same values, `# over the two RGB triples` on the same line -
so those four files are `skip` and there is nothing left to take from his model
code. The map half is his: a spray brush, custom climates he calls M2EX,
a Koppen seeder, and a 3D preview he has just fixed and textured.

**Four gaps filed, none rated**: M18 the map in 3D, M19 climates past the
twelfth, M20 the scatter brush, M21 `texture_density`, plus M16 split so its
playback half can be taken without its editor half. `ROADMAP.md`'s
*2026-09-17 pass* holds the evidence and the three things to send back to him.

**M18 is built (2026-09-20), asked for rather than rated, and the entry
under-read it in one direction and over-read it in the other.** It was filed
as an L; it came in well under, because the two things the entry itself said we
would not have to solve - the textures and the water types - are most of what
makes his file 612 lines. And his sea rule is not one rule but two, where
`mapvocab.is_sea_height` is one and is the measured one. **A fourth thing to
send back to him**, beside the three above: the 2048-step cap he needs because
his heights are the raw `2W+1` TGA is unnecessary on the `fit=tile` view, which
is one pixel a tile at the block centre the engine samples. M19, M20 and M21
are still unrated and still the user's call.

**M21 is the one that may be a defect rather than a feature.** `mapterrain.parse`
drops a root-level `texture_density` line, and if any installed mod declares one
the terrain picture has been tiling at a rate the game does not since 23a.
Measure before building.
### Decisions
- 2026-09-17: **The reference tool is a mirror in both directions now.** His new
  `.cas` and `.mesh` readers are our two modules transliterated, comments
  included, two days after ours were published. Nothing is owed either way and
  the credit in the README stands, but the manifest has to say so: reading his
  model code for format knowledge is reading our own back, and a `port-concept`
  that has become `skip` is a real change to what the mirror is for.
- 2026-09-16: **A default is what somebody does first, every time, before they
  can start.** The settlement names and the terrain textures opened off and were
  turned on at the start of every session on every mod. A switch in that state
  is not a default, it is a chore. The test of one is the first thirty seconds
  of a screen, not what is cheapest to draw.
- 2026-09-16: **What the browser opens on and what an unasked request draws are
  two questions.** Moving `GAP_DEFAULT` with the screen's habit broke six checks
  that are about the drawing rather than the UI, and rightly. The browser sends
  `&gap=` every time, so the two can differ and one of them can stay loud.
- 2026-09-16: **A panel that is always up is a panel paid for on every errand.**
  20a's ruling put the layer stack outside the tabs, which was right, and under
  the tab body, which cost 45% of the column whatever you were doing and lost the
  stack entirely when the column was collapsed. Outside the tabs does not have to
  mean inside the column - the map has a foot.
- 2026-09-15: **Measure the premise, not only the feature.** Phase 30 was
  scoped around "15 pink tiles on DaC, so this is the paint tool"; the installed
  set has changed and one mod now draws 159,855 of them because it has no
  texture folder at all. The feature was right either way, but what it is FOR
  was not. Re-measure a write-up's numbers before building on them - third time
  in six phases.
- 2026-09-15: **A missing folder is one sentence, not one per file in it.**
  Thirty gap rows naming thirty textures all said the same thing and each blamed
  the wrong file. Check the container before the contents, and report at the
  level the fault is at.
- 2026-09-15: **A key on a record is not always that record's own key.** The
  `legion:` line points at another province's name key on 119 of DaC's 199, and
  the first draft of the panel labelled it as this province's third name. A row
  that shows a key has to say whose it is. The same question is worth asking of
  every other line this tool reads as a name.
- 2026-09-15: **Report the file's odd states, do not tidy them.** 58 provinces
  in two music types and 2 named twice in one are what the installed mods
  actually ship; the engine plays one of them either way. The panel says which
  it is and the plan says what saving would resolve, rather than a writer
  silently making the file neat under somebody.
- 2026-09-15: **A control built for a 336px column does not move to a strip
  unchanged.** The five tools were a grid with the glyph over the word and the
  layer picker was `flex:1 1 100%`, both of them right in a panel and both of
  them wrong on a toolbar - the first cost 107px of covered map, the second a
  whole second line. Moving a control means re-deciding its shape, not just its
  parent.
- 2026-09-15: **A habit rides in `cmapLayerState`; a thing somebody is doing
  right now does not.** `paint_row` is in every named view and `p.on` is in
  none, because a preset that arms the brush is a preset that starts editing a
  map. The line is worth stating: the next switch added to this screen has to be
  put on one side of it.
- 2026-09-15: **A control that sizes itself and a width somebody dragged cannot
  both own the same element.** `.cmside.wide` is a class and `splitInstall`
  writes an inline flex, so the inline one wins and the Code View stopped
  widening. `cmapWireSplit` takes the inline width off while a self-sizing state
  is up and puts it back after, which is exactly what `edPrevMin` does in
  `editor.js`. Three callers of `splitInstall` now, one rule.
- 2026-09-15: **"Surface it once" means once per screen, not once per manual
  pick.** Re-arming the automatic tab switch every time somebody chose a tab by
  hand reads as the considerate version and is the annoying one: a person on the
  Paint tab clicking province after province is painting. One switch teaches
  where a click lands; a dot says it every time after.
- 2026-09-15: **A pinned panel has to be capped or it is not pinned, it is the
  column.** The layer stack at its natural height is 794px of an 842px column,
  so "it stays visible whichever tab is up" cost a `max-height` and a second
  scroller. Worth saying out loud because the next pinned thing will be the
  same.
- 2026-09-15: **Checks that read a table do not see the layout.**
  `test_web_modules` was 34/34 green while all six tab groups were showing at
  once, because `.cmgroup{display:flex}` beats the UA sheet's `[hidden]` and no
  check looks at CSS. The browser found it in one screenshot. Run the screen.
- 2026-09-15: **A phase is scoped against the tree, not against the write-up.**
  43 said the toolkit would not write the three rosters; 16j had written them,
  with the radio control and the byte-exact tests, and the four sentences it
  read as missing writers were four guards doing their job. The first move in a
  phase is to run the thing the write-up says does not exist. Second time in
  three phases - 40 withdrew an inferred crash the same way.
- 2026-09-15: **Fatal when the save creates the state, a warning when it only
  reports it.** `camp.no_playable` refuses a roster save that empties the
  playable list and says nothing more than before when the file already arrived
  that way, because the screen that would refuse is the screen that repairs it.
  `check_rosters` gets the before-state as an argument rather than a severity
  flag, so the read path did not have to change at all.

- 2026-09-12: **A file that will not decode is not a file that is missing** -
  now true rather than scoped. `png_bytes` answered both with a 1x1
  transparent PNG, and that conflation is what let the strat model bug through
  four layers. Absent stays blank and stays quiet; present and unreadable is a
  fault, `strict=True` is how a caller asks to be told, and the blank served
  for one is no longer cached so replacing the file is enough to fix it.
- 2026-09-12: **The scoping said the art was packed and it is loose beside the
  stub.** Phase 29's own write-up blamed a `.pack`; the measurement says a
  mod's packer converts each `.tga` to `<name>.tga.dds` and truncates the
  original, and 1,171 of the 1,174 zero-byte files on the two installed mods
  are exactly that pair. `cas.texture_path` took the stub because it *existed*.
  A candidate list ordered by name alone cannot tell a file from a placeholder
  - it has to prefer one with bytes in it. **Reproduce before scoping**: four
  correct diagnoses above a wrong one still leave the bug in place.
- 2026-09-12: **Say what was measured, not what it is blamed on.** The
  temptation was to have the panel announce "this mod keeps its strat textures
  in a `.pack`", which is the sentence the scoping asked for and is not true.
  Nothing here reads a `.pack` index, so nothing here may claim what is inside
  one: `icons.fault` reports the size and the partner file it can see, and
  `factions.no_file_note` counts the archives it can list and says the file is
  not loose. An empty `packs` folder is not an archive - Third Age Reforged
  has one.
- 2026-09-12: **A cut-out rule belongs to the format it was measured on.**
  `if(base.a < 0.35) discard;` is what makes a plume a plume on a unit's
  `.mesh`. Applied to a `.cas` whose sheet came back degenerate it deletes the
  model, and the survivor is whichever mesh had no material at all. A shader
  constant shared between two decoders is a decision about both.
- 2026-09-12: **A delete is a rename to nothing.** 19b measured where a province
  is named - fifteen files in Divide and Conquer, twelve in Third Age Reforged -
  and G1 walks that list rather than one of its own, removing the name where a
  rename would substitute it. The two agree about the campaign script for the
  same reason: it is a grammar nothing here parses, so it is listed line by line
  and never written. A second list of "where a province is named" would have
  been a second list to keep right.
- 2026-09-12: **Land goes whole to one neighbour it touches, and the reason is
  16e's own rule.** Geomod says "usually an adjacent one" and does not say
  which. A tile-by-tile share-out between several neighbours is the obvious
  generalisation and cannot be proved to leave anybody in one piece; one
  adjacent heir can, because two contiguous areas that share an edge make one.
  Offering every neighbour ordered by shared border is the part that is better
  than the arbiter, not the splitting.
- 2026-09-12: **Placed by tile means not orphaned.** Geomod's manual warns that
  "resources, forts and characters will remain" when a region goes, and that
  warning is half wrong: all three carry coordinates, the coordinates do not
  move, and what changes is whose province they stand in. The panel counts them
  and names the heir. The one thing genuinely filed under a province NAME is
  `descr_strat.txt`'s `region <name>` section, and that is the one thing moved.
  `mapsnap.nearest` was expected here by the brief and was not needed - a delete
  moves no coordinate, so no placement rule can be broken by one.
- 2026-09-12: **A new campaign is a copy of one that runs.** The engine reads
  more than a dozen files out of a campaign folder and a missing one is a load
  failure with nothing on screen to explain it, so a template or a skeleton
  would be a way of shipping that failure. What a copy alone gets wrong is three
  things, all of them in `campnew.py`: the compiled `map.rwm` must not travel,
  the `campaign <name>` header must name the copy, and 18a's menu keys are built
  from the folder name so a copy inherits none of them.

Older decisions are pruned into `STATE_ARCHIVE.md` at the ten this file's
contract allows.


## 2026-11-06 - Automatic official-release updates implemented, uncut

After finishing the requested EDB/Excel planning (109-116), implemented the
separately requested updater as Phase 117. Official GitHub releases are checked
in the background; portable packages download verified updates and install at
the next launch/restart through a private worker, preserving config and rolling
back on installation/startup-check failures. The release builder emits a manifest.
Settings has status, an automatic-update switch, Check now and Restart to install.
Source checkouts are not overwritten. Twenty-two updater tests, web modules and
i18n checks passed; real embedded-Python detached-worker E2E passed on a disposable
install. The wider startup suite was blocked by an early fixture assertion and
WinError 10013 socket permissions; full interactive UI is unclaimed. Details in
CODEX_HANDOFF.md and ROADMAP_ARCHIVE.md. No commit or release.

## 2026-11-06 - EDB pipeline and editable sheets planned

Inspected the user's EDB Reader scripts/references, Unit script Excel/ZIP
workflow, Fynn tool source and screenshot. Scoped Phases 109-116 in ROADMAP.md;
source evidence and migration concerns are in upstream/EDB_SHEETS_WORKFLOW.md.
No application implementation or source/mod edits. A separate subsequent user
request asks for automatic GitHub release updates after this planning work.

## 2026-11-06 - Guided unit builder integration scoped, no implementation

On the user's request to incorporate lupinemaverick's Stainless Steel: Reforged
Unit Builder with permission to reuse code, followed by "dont do it all in one
go make phases in the roadmap", added Phases 102-108 and their independent
completion gates in ROADMAP.md. Source/schema audit precedes calculator, UI,
project portability, unit installation, mercenary pools and final verification.
Inspected commit `d4ed9368d0db3da2000bc895e96f52a83b93cb67`; source mapping and
profile/runtime compatibility findings are in `upstream/SSR_UNIT_BUILDER.md`.
STATE.md points at the scoped work without replacing existing priorities.
Codex's change marker is in CODEX_HANDOFF.md. Documentation checks passed;
application/upstream suites were not run. No implementation, mod write, commit
or release. Resume with Phase 102 only, not the whole integration.


## 101, later the same day - unit and building ideas, and the screens users found hard (2026-11-03)
Built 101r-101x (ROADMAP_ARCHIVE): Delete takes the unit out of every file,
recruit pools carried up the chain, M2EX / REX attributes and every
attribute explained, the game's log and Health's checks in plain words with
a button to the fix, readable error messages and a bar for a screen's own
fault, a quiet console window, Preview for Probe. Checked against a stand-in
install (a two-unit mod and a system.log written for it), with screenshots.
The whole suite on this branch against the session's first commit: the same
7 suites fail in both, each needing a real install, the registry or a tool
this container lacks; no new failure. New: test_delete_refs 14.

## 101 - the user's list of 2026-11-03, in a cloud session (2026-11-03)
Fourteen items from the user. Built without a mod installed: 101a-101g (the
entry list's scroll, Apply without a Probe and a plain preview, faction Find
boxes, armour levels and models made the same on both screens with automatic
levels, the 3D column following the tiers, the creator opening the new unit in
the editor, *Copy from type*, and a unit's animation records editable). Already
there: building lines and whole factions from another mod. Left in ROADMAP as
101h-101m: the animation cleaner (Phase 85 may already be most of it), the strat
model cleaner, captain / leader / faction models in the Models Editor, the
creator's other two tier modes, which screen "Install" meant, and trying the UI
in the real app. Tests: `test_animentry` 15/15, `test_i18n` 37/37. Strings are
English only; the other languages fall back to it until translated.

## 30 - a missing texture without the pink, and the mod the report was about (2026-09-15)
The fifth phase of the day. The feature landed as scoped; measuring it first
turned the premise underneath it over.

**"This is not the installed mods at rest. It is the paint tool."** True when the
write-up was written, against DaC's 15 pink tiles and Reforged's none. The
installed set has changed since. **`vanilla_kingdoms_uncompromised` has 159,855
pink tiles - every land tile it has, 57.6% of its map** - because it ships **no
`terrain/aerial_map/ground_types` folder at all**; its aerial textures are inside
the packed data the way the stock game's are, and nothing here reads a `.pack`.
Tick the terrain on and the whole land mass is magenta. That is the report, and
it is a mod at rest rather than the brush.

**One sentence instead of thirty.** The old reading wrote a gap row per texture
filename - thirty of them on that mod, each blaming `descr_aerial_map_ground_types.txt`
for a folder that is simply not there. `plan` checks the folder first now and
says it once, naming the folder, the count and why a packed mod looks like this.
Ten rows against thirty-nine, and the pink total is unchanged at 159,855, which
is the invariant that matters.

**The colour.** `GAP_FILLS`: magenta (TWMapReader's, the default), a neutral
dark grey, and the sea - the honest answer for the case every gap on DaC is,
fifteen tiles the ground types call ocean or sea_deep and the heights call land.
An unknown name falls to the default rather than raising: this is the drawing,
and a query string is not worth a 500.

**Never a choice to hide a gap.** The count moved with the wording only - "drawn
neutral", "drawn sea" - and `terrain.texture` stays in the Check panel whichever
is picked. The suite checks both: that the three kinds of gap change colour
together, and that the count, every gap row and every tile that *did* draw are
byte-identical whichever fill is asked for.

**In both caches or in neither.** The colour is baked into the PNG, so
`/api/map/terrain` takes `&gap=`, the disk-cache token gained `|gap|<name>`, and
the browser's `shot` is keyed `mod|campaign|season|gap`. Verified over HTTP: the
three fills are three different PNGs (29,501 / 29,309 / 16,218 bytes on that mod
- `sea` compresses hardest because land and sea become one colour), each with
its own `X-Map-Gap`, and `&gap=chartreuse` answers 200 in magenta.

**One pre-existing red was this all along.** `test_mapterrain`'s "every texture
it draws with is really in `terrain/aerial_map/ground_types`" has been failing on
that mod, asserting a fact about the mod rather than the tool. With no folder
there is nothing for it to be true of, so it says what it measures instead.
**84/84 against 72/73.**

**Verified in the running app**, which is where the point of the phase is
visible: the same map, same layers, magenta and then neutral, and the second one
is a map you can read. `tests/test_web_modules.py` 75/75 against 66.

## 33 - three small map wins, and three facts about the installed mods (2026-09-15)
The fourth phase of the day. Three items banked in one sitting, as the scoping
intended; what it did not intend is that each of the three would turn up
something measured that it had not known.

**T10 - the tile on the clipboard.** `c` copies what is under the pointer, or
the centre of the view when the pointer is off the map, and there is a button on
the picked tile's own heading. The form is `x 109, y 147`, **measured off
vanilla's `descr_strat.txt`** rather than chosen - every `character` line in it
ends that way - and it is the **game** y, which counts from the bottom. A copy
that handed over the image y would put a general on the wrong side of the map,
so the arithmetic is asserted in the suite rather than left to be found in a
save game. *The write-up's "the shift-X detail is the model" has no referent
anywhere in the tool or its history;* taken as `c`, beside `t` and `f`.

**G2 - the province's music type.** `mapquery.set_music_region` is the third and
last call against that file, and it is the drop and the add in order, because a
move is exactly that and one of the two rules belongs to each - "out of every
line" is the drop's, "onto the end of the last line" is the add's. The wanted
block is checked before anything is removed, so a name asked into a type the
file has not got cannot come off its own line and land nowhere.

`campfiles` has a fourth `what`. It is the odd one: the file lives beside the map
layers rather than in the campaign folder, so **no campaign is sent** and every
campaign on a map hears the same thing. `map.rwm` is not deleted - this file is
read at load rather than compiled into the map.

*Measured: a move changes exactly two lines and the line count does not* - the
one the name leaves and the one it joins. Moving back is not byte-exact and is
not asserted to be, for the mercenary pool's reason one file over.

*And two states of the same shape, both real here.* **58 provinces of
`vanilla_kingdoms_uncompromised` sit under two music types**; **2 of Vanilla
Redux are named twice inside one type**. Neither DaC nor Reforged has either.
The engine plays one of them regardless. The panel says which, saving resolves
it, and the plan names that as a change rather than tidying quietly.

**G4 - the legion's display name.** The row was nearly free, as 19b said: 19a's
writer already took any key in that file, so `region_names` returning a third
row and the panel drawing it was the whole job.

*What was not free was noticing that the legion need not name this province.*
DaC is the only installed mod that writes the line - **199 of its 200 records** -
and only **80** point at the record's own name. The rest point at another
province's key (`Rhudaur_Province` reads `legion: Eregion_Province`) or at a
settlement's (`Imladris`, `East_Moria`). So the row follows the line rather than
assuming the region, and the label says when the key is somebody else's.

*It found a defect on the first province it was pointed at.* **115 of DaC's 116
distinct legion values already have a line in the names file**; the one that does
not is `Thorenhad_Province`, on `Suduri_Province`. The panel says "no line in
this file yet" against it.

**Verified in the running app against DaC**: the panel draws all three, `c`
copies `x 300, y 344` for the tile hovered at image 300,142 and the view centre
otherwise, the legion row reads `{Eregion_Province} - another record's key`, and
the music picker lists all 16 of DaC's types with `angmar` selected. The
clipboard API is blocked inside the preview pane, and the fallback puts the text
in the toast, which is what `sprites.js` already does for the same reason.

`tests/test_web_modules.py` **66/66** (was 54), `tests/test_campfiles.py`
**101/101** (was 92) with the music save and its undo against a throwaway copy of
a real mod, `tests/test_namekeys.py` 64/68 against a clean tree's 63/67 - two
checks added and the four failures unchanged - `tests/test_mapquery.py` 118/118.

## 28b - the brush over the map, and a tooltip that stops moving (2026-09-15)
The third phase of the day and the second half of 28. Both halves landed as
scoped; what the scoping did not have was a fifth reason the tooltip moved and
three rules about what a toolbar does to controls built for a 336px column.

**The brush is over the map it paints.** `.cmbar` is two rows - the view
controls since 16c, and `#cmPaintBar` holding the arm button, the five tools,
the size and shape and the target layer. The panel keeps the palette, the
wizard, undo and redo, the save and the unsaved count: what is read rather than
reached for. `cpaintToolsHtml` split into three so the bar could take the
buttons while the panel kept the four sentences about the water brush's measured
sea colours, and `cpaintWire()` became `cpaintWireIn(box)` so both places wire
the same five controls without either knowing where the other put them.

**A habit, not a session.** `cmapLayerState` carries `paint_row`, so a named
view puts the row back; `p.on` stays out, because a view that armed the brush
would be a view that starts editing a map. The suite checks the snapshot reads
the settings and never the paint session.

**Three layout rules, each learned by looking.** The panel's tools are a
five-column grid with the glyph over the word - that is how five tools fit a
336px column, and on a strip it made the bar 107px of covered map. `.cptg` is
`flex:1 1 100%`, which is what makes the layer picker its own row in the panel
and what pushed it onto a second line here with 350px of stage to spare. And an
absolutely positioned flex column with wrapping rows picks a narrower width and
wraps inside it, so the bar needs `width:max-content` for `max-width` to be the
only thing that ever wraps it. Two rows, 73px, 844 of 1202px on DaC at 1600.

**Four causes of the tooltip moving, removed as scoped.** A head of two lines
whether or not it has them; a row per layer the manifest names, a layer with no
value saying so instead of writing nothing; a markers block of `CMAP_TIP_MARKS`
lines from the moment that layer is ticked; and a width rather than a maximum,
everything clipped on its own line, because a name that wraps is a box that
changed height.

**The fifth was the last pixel and nobody had noticed it.** `.count` is 11px
against 11.5 and the rows are `align-items:baseline`, so any row carrying a code
in `.count` moved every row below it by one. `.cmtip .count{font-size:inherit}`
and `height:1.5em` on the row fixed it. Six probes - a settlement marker, the
tile beside it, a far province, the sea, the map's last tile, a mid-map tile -
then gave **the same 320px width, the same 246px height and the same ten row
positions to the pixel**. With the markers layer on it is 306px and identical
across a tile carrying three things, its neighbour and open sea, and a tile
carrying six shows two lines and "…and 4 more" in the same box.

**Measured rather than reasoned about, twice over.** The first draft of both
halves passed every check while the bar was three rows tall and the tooltip
still drifted a pixel; the checks read the source, and the source was right. The
browser is what said otherwise - the same lesson 28a wrote down this morning.

`tests/test_web_modules.py` **54/54** against 34/34, twenty checks added.
`tests/test_maplayers.py` 51/51.

## 28a - the side column becomes a tab strip (2026-09-15)
Taken as the next phase off block one, after 43 the same day. The scoping held
in full, which is the first time in four phases; what it did not say was found
by looking at the screen rather than by reasoning about it.

**The grouping table.** `CMAP_TABS` in `campmap.js` - Map (Campaigns, Find,
Views), Validate (the read's findings, then Check), Query, Paint (Paint,
Markers, Events), Province (the picked tile, Settlement, Characters, Forts,
Delete), Campaign (Campaign settings, Strat models). Sixteen panels, six tabs.
`#cmLayers` is in none of them and the suite asserts it: 20a's ruling is that
the stack is the ten files the map is made of and it is what the number keys
tick, so it stays under the strip whichever tab is up.

**Nothing but the shell had to change.** Each group is a `<div>` that is hidden
or not and every panel keeps the id its own module writes into, so the fifteen
panel modules were not touched. `campforts.js` changed by one line, for the
fort click.

**"Switched to, once" is once per map.** The first draft re-armed the automatic
switch on every manual tab pick, which is the obvious reading and the wrong
behaviour - somebody on the Paint tab clicking province after province is
painting, and being dragged to Province each time is the annoyance, not the
help. `cmapSurface` switches once and puts a dot on the tab every time after.
That also gives the dot real work: under the first draft it was almost
unreachable. A collapsed column is never opened by a map click at all.

**The layer stack had to be capped.** Pinned at its natural height it is
**794px on DaC** in an 842px column - ten layers with their legends and 20a's
two readings - so the tab body got nothing and the strip was the old stack with
extra steps. `.cmside > .cmlayers` is `flex:0 1 auto`, `max-height:45%`, with
its own scroller; `.cmbody` scrolls between the strip and it. Two scroll regions
in one column is what "the layers stay visible" actually costs.

**`.cmside.wide` and the drag cannot both size the column.** `editor.js`'s
`edPrevMin` has the same problem and the same fix - an inline flex beats a
class - so `cmapWireSplit` takes the inline width off while 16d's Code View is
up or the rail is showing and puts it back, at the saved width, when either
ends. The drag is `splitInstall`'s, a third caller beside the 3D dock and the
BMDB browser.

**Two faults only the browser found.** `.cmgroup{display:flex}` beats the UA
sheet's `[hidden]`, so all six groups showed at once until
`.cmgroup[hidden]{display:none}` went in - the checks were all green while that
was true, because they read the table and not the layout. And six tabs wrap to
two rows at 336px, which is fine, except that the collapse control was on the
end of the strip and landed wherever the wrap left it; it is on the header line
now.

**Verified against DaC in the running app**, every exit criterion: the first
click surfaces Province and the second marks it, the collapse leaves a 40px rail
of six icons that opens from itself, a pointer drag on the bar moves 336 to 426
and saves it, a reload opens collapsed-and-426 when that is what was left,
`cmapResetView` puts back the first tab at 336 with the column open, a named
view carries the tab and the width while a preset saved before 28a names neither
and leaves both alone, and the stacked layout under 1000px drops both scrollers
and the bar.

**One repair that was not the phase.** Two CSS blocks in `web/index.html` had
been written one character per line by a bad edit earlier in the same session -
valid CSS, since CSS ignores newlines, which is why every check stayed green.
Both are rebuilt and the whole file is scanned for the shape.

`tests/test_web_modules.py` **34/34** against 22/22, twelve checks added.
`tests/test_maplayers.py` 51/51. `test_campview` 77/80 and `test_campmap`
143/148 are identical on a stashed clean tree, so neither is this.

## 43 - playable, unlockable, not playable, and a phase that was already built (2026-09-15)
Taken as the next phase off block one. The write-up said the toolkit reads the
three rosters and will not write any of them. It writes all three, and has since
16j.

**What was already there.** `stratcamp.plan_campaign` takes `what="rosters"`;
`_roster_splice` replaces each list where it stands; `roster_block` keeps the
indent the block's own entries use, falling back to the one tab all 56 real
entries are written with; the campaign is a query parameter, so it is per
campaign and not per mod; and the Who plays tab in `web/js/stratcamp.js` is
already the three-way radio per faction the phase asked for, `cjRoster`, with
its own comment saying why it is radios rather than three text lists. Part 4 of
`tests/test_stratcamp.py` moves a faction between lists and checks the indent
survived; part 5 saves one on a real mod and undoes it byte-exact.

**The "missing four times over" was four guards read as four refusals.** The
sentence *"this would change the playable, unlockable or nonplayable lists"* is
in `stratcamp.py`, `stratchar.py`, `stratedit.py` and `regiondel.py` because a
settlement edit, a character edit and a delete each refuse to touch a roster
nobody asked them about. That is those writers being correct.
`stratcamp._guard` already exempts the three saves that may move a name -
`rosters`, `create`, `delete`.

**One sentence of the phase was true, and it is the refusal.**
`camp.no_playable` was a warning, so moving every faction into `nonplayable`
saved with a note attached. It is fatal now, and only when the save is what
empties the list: `check_rosters` takes the lists the save started from as an
optional third argument. Called with nothing - which is what `campaign_detail`
does, and it is the whole read path - an empty `playable` list is still only
reported.

**That split is 40's ruling used again.** A flat fatal would refuse the save of
a campaign that already had no playable faction, which is the one file where
this screen is the repair, so it would trap the only person who could fix it.

**Measured.** Six campaigns on this machine, every one with at least one
playable faction: the four mods' imperial campaigns at 26, 27, 31 and 18,
vanilla's at 5, the Norman prologue at exactly one. The prologue also writes an
`unlockable` block with nothing inside it, which is why an empty list stays a
shape the writer keeps. The refusal was checked against all four installed mods
and an ordinary one-faction move was checked to still go through on each.

**One failure found and not fixed, because it is not this phase.** Vanilla
Redux writes `random_persona_weights 15 42 25 18` on its campaign header;
`stratcamp` does not know the word, so the header-words check in part 2 has been
red on that mod since before today. The line round-trips - `serialise` hands
back the file's own bytes - so it is a reporting gap of the same shape as
`marian_reforms_activated`, not a round-trip one.

`tests/test_stratcamp.py` **114/115**, against 112/113 before, three checks
added for the three severities.


## 29, with B4 - the strat model viewer, and a stub that beat the art beside it (2026-09-12)
Taken as the next phase off block one: the only defect in either block, and the
only new phase reaching both release lines. It took B4 with it, as the roadmap
said it might.

**The scoping was wrong about the root and it was the root that mattered.** The
write-up blamed a `.pack` - Divide and Conquer ships 1,172 zero-byte `.tga`
files under `data/models_strat`, so the real art must be inside an archive.
It is not. It is **loose, in the same folder, one extension further on**: the
mod's packer converts each `.tga` to `<name>.tga.dds` and truncates the
original instead of deleting it. `cas.texture_path` already knew that name -
its own docstring called it "how the packer leaves them" - but it took the
first candidate that *existed*, and a zero-byte file exists.

Measured across both installed mods: 1,172 zero-byte `.tga` in Divide and
Conquer and two in Third Age Reforged, and **1,171 of the 1,174 have their
real DDS beside them** under exactly that name. The three that do not are all
called `XXXX...`, the modders' own mark for a file they have switched off.
Nothing else in either mod is zero bytes. After the fix, a sweep over all 926
of Divide and Conquer's `.cas` files finds **no material at all** resolving to
something that will not decode, and `anduin_city_4.cas` - the 44-group
settlement that was drawing as one white box - draws whole.

The four faults above it were all real and all fixed, because each is wrong on
its own and the next mod to trip one will not trip it in this order:
`_decode_to_png` answering an unreadable file with a 1x1 transparent PNG;
`/model_texture` therefore answering 200; the viewer believing the sheet; and
`V3_FRAG`'s cut-out `discard` then deleting every textured group, leaving
whichever mesh had no material - the cube. The flicker was the model drawn
correctly for the frames before the images landed.

**What was deliberately not built.** The panel was supposed to say "this mod
keeps its strat-model textures in a `.pack`". Nothing here reads a `.pack`
index. The format was probed far enough to know that the index offset is not a
fixed function of the header - a formula derived from `localized.pack` held for
that file and broke on four of the other five - and reverse-engineering it is
not this phase. So every sentence the tool now prints is something it measured:
a file's size, the partner file beside it, the number of archives it can list.

**B4** was the same shape in another file. `renames._names` read the slot list
off disk, got an empty list, and `_validate` refused *every* faction with
"there is no faction slot called X" - a claim about the faction, and untrue;
`factions.overview` refused the whole screen with a different sentence about
the same absence. `factions.no_file_note` is now the one place that sentence is
written and both callers use it. An **empty** `packs` folder is not an archive,
which had to be checked because Third Age Reforged has one.

**Verified in the running app**, not only in tests: the settlement drawing
whole with its three sheets uploaded, the `.mesh` viewer still cutting out
correctly (the orc's hair and fingers), and the facts panel printing the 415's
own sentence for a sheet that will not decode.

`tests/test_stratart.py` is new (40 checks) and covers all five levels plus B4;
the affected set was re-run and passes. `test_campstrat`'s three failures were
re-checked against a stashed tree and are the installed DaC build, as
documented.

## Decisions pruned from STATE.md, 2026-09-12, after Phase 29

The list passed the ten its contract allows when Phase 29 added three. These
four are the 2026-09-12 review's, kept because each is a rule about how work
gets scoped rather than about a module.

- 2026-09-12: **A rating is a signal, not an instruction, and two of them were
  overridden on purpose.** The mercenary repairs rated five stars and are not a
  phase: a rule and the repair for it are one piece of work, and splitting them
  is how a validator ends up with findings nobody can act on. The EDU ceilings
  rated three and were pulled up into Phase 39 by the model ceiling beside them,
  because both come out of one document and neither is a session alone.
- 2026-09-12: **One list, not two.** The Later table of 2026-09-05 and the
  TWCenter candidate tables said different things about the same work in two
  places, which is exactly how the old `ROADMAP.md` reached three thousand
  lines. They are now the single *Future roadmap* section. The 2026-09-05 triage
  board itself is gone from the artifact gallery and nothing went with it: all
  thirteen of its Later items were copied into this repository at the time, and
  all thirteen were on the 2026-09-12 ballot.
- 2026-09-12: **Measure the complaint before scoping the fix.** The pink was
  reported as jarring and the installed mods have fifteen pink tiles and none.
  That does not make the report wrong, it makes it about the paint tool rather
  than about a mod at rest, and the two want different work. The same pass
  turned four proposed river rules into four rules that find nothing on either
  installed map, which is worth knowing before a session is spent on them.
- 2026-09-12: **A rule we wrote down is not a rule we check.** This document
  has said since 16a that a river has a white pixel at its source. Nothing ever
  checked it. The river cross-reference found three more of the same kind, and
  the lesson is that the format reference and the rule set need reconciling on
  purpose, not as a side effect of the next phase that touches them.


**Where the rest went**

| You want | Read |
|---|---|
| where the project is now | `STATE.md` |
| the next thing to do | `ROADMAP.md`, Backlog |
| what a finished phase built, and its exit criteria | `ROADMAP_ARCHIVE.md` |
| what is still unported from the four references | `docs/upstream/REFERENCE_GAPS.md` |

## Decisions pruned from STATE.md, 2026-09-12

- 2026-09-12: **A tint is the canvas `color` blend, and nothing else.**
  TWMapReader greyscales a region's pixels and then applies an HSB filter set to
  the tint's hue and saturation; the blend takes the source's hue and saturation
  and the backdrop's luminosity, which is the same operation in one step and in
  hardware. His brightness stretch and its two cutoffs do not port, and the
  reason is worth keeping: they exist to stop a filter that *replaces* the
  brightness from crushing the relief, and the blend never touches it. Reading
  what a reference does is not the same as copying how it does it.
- 2026-09-12: **Anything that blends against the map is drawn on the screen, not
  into the composite.** The layer composite is one pixel a tile and 23a's
  terrain is four, so a colouring blended into the composite would be a tint of
  the wrong picture. The fill and the frontiers went out as two canvases at the
  same time, because a border colour has almost no saturation and a `color`
  blend of it is a grey wash rather than a line.

The list had reached twenty-six and the contract allows about ten. These are
the sixteen oldest, verbatim, newest first; the ten that stayed are in
`STATE.md`.

- 2026-09-12: **A colour cannot say which group a province is in, so the server
  says.** A presence map has a real group labelled "none" painted `NO_GROUP`,
  which is the same grey a province in *no* group is painted. Inferring the
  group from the fill put a frontier round every ungrouped province. The payload
  carries `bands` now, and the browser infers nothing.
- 2026-09-12: **Two implementations of one picture get one test that runs both.**
  The panel has said since 16g that what is on screen and what an export writes
  are the same picture, and for borders it was not true: the browser grouped by
  each province's own colour and the export by the group's. Running `cqGroups`
  and `cqBorders` in node against `_draw_borders` over one map found that and a
  second fault in an afternoon; neither had been found by reading the code in
  three phases of looking at it.
- 2026-09-12: **A picture of the terrain says what it could not draw.**
  TWMapReader draws a texture it cannot find pink and reports it, and 23a took
  that rule and widened it by one case: a tile can have no texture because the
  file names one that is missing *or* because nothing names one at all, and both
  are pink and both are counted. The second found the fifteen DaC tiles whose
  height says land and whose ground type says sea, which 16a had measured and
  nothing had ever reported. A picture that is mostly right is the hardest kind
  to check, so it has to say where it is not.
- 2026-09-12: **The terrain is a reading of two layers, so it lives on one of
  their rows.** 20a's ruling, applied to something four times the resolution of
  the composite: the stack stays the ten files the map is made of. What is new
  is that it cannot go *into* the composite - that is one pixel a tile - so it
  is blitted under it, and one function answers "is the backdrop being drawn"
  for the blit, the composite's opaque background and the composite's cache key.
  Two of those three disagreeing is a black map.
- 2026-09-12: **A composite of the map on the screen is keyed on the pixels, not
  on the files.** There is a paint tool on this screen; a stroke changes the map
  object and nothing about the file until somebody saves. Hashing the two layers
  is four milliseconds against a second to rebuild, and it is the difference
  between a picture of what will load and a picture of what did.
- 2026-09-12: **An exact colour-to-index pass belongs in Pillow's C, and it
  fits.** `Image.quantize` with a fixed palette is the obvious C route and 16a
  measured what it costs: 1,320 tiles on the wrong region. Ranking each band
  among the values that occur, packing red and green and ranking the pairs that
  really occur, puts three ranks in a byte exactly - 160 ms of Python becomes
  10 ms, and the suite checks the two byte for byte on every installed map.
- 2026-09-11: **The screen draws the map the campaign reads, and the brush
  stays where it paints.** A campaign that ships its own map files is drawn and
  judged on them, and the brush, which only ever paints world/maps/base, is
  refused there with the campaigns that do show it. Painting a map nobody can
  see would be the one stroke a paint tool must never make.
- 2026-09-11: **A check of an interaction drives the interaction.** 22a's
  browser check called the drop and passed; 17d's drag had never dropped,
  because the pointer's travel was counted only for a pan. 22b dragged with the
  pointer and it failed at once. Calling the function a gesture ends in proves
  the function, not the gesture.
- 2026-09-11: **A refusal names the nearest tile that would do, and the rule
  it came from stays the only copy.** D10 is one search over four predicates -
  the marker rules, the shore rule, the object rules and the sea rule - each
  still living where it did. "No" with no way forward leaves somebody clicking
  round the coast one tile at a time.
- 2026-09-11: **Where a new record goes is derived from the map and the file,
  never typed.** Demir's dialog has a region box; here a new fort is filed under
  the province under its tile, because 393 of DaC's 400 are, and a new section
  goes where the file says sections go - under Third Age Reforged's own
  `start of regions section` banner, in front of DaC's scripts banner. The
  exceptions stay visible, counted on the file being edited, with one button to
  refile. A box somebody has to fill in correctly is a box that will be filled
  in wrong.
- 2026-09-11: **The map screen never reads a canvas back.** A user's browser
  said "no region" over most of Third Age Reforged and read dense forest,
  0,64,0, as 0,65,1: canvas anti-fingerprinting (Brave's shields, Firefox's
  resist-fingerprinting, privacy extensions) noises every getImageData, and our
  in-app browser does not, which is why no test here saw it. Layers now arrive
  as raw bytes (`layer?format=rgb`), `cmapRawOf` is the one read, and canvases
  are only written. The node harness's canvas throws on a read.
- 2026-09-11: **A raw save refuses only on the bytes, never on the parser.** It
  refuses a stale signature, a character the file's encoding cannot hold, and a
  file that does not survive a read and a write unchanged; what the toolkit's
  own reader objects to is a warning. An escape hatch that closes when the
  parser disagrees is not one.
- 2026-09-11: **Gap or note is measured per file on the installed mods.** A gap
  is a record every real faction has; a note is one working factions go without,
  shown and never counted. It moved three of Demir's calls and dropped one check
  outright, and "copy what is missing" copies gaps only.
- 2026-09-11: **A label with no room is left off and counted, never drawn over
  another.** TWMapReader draws it anyway; two names on top of each other are
  neither readable. It is honest because it is measured: zooming in never names
  fewer, and from 8 px a tile every settlement on all three maps is named.
- 2026-09-11: **Nothing is released until the roadmap is finished.** The
  user's instruction, and it suspends the cut-as-it-lands rule of 2026-09-09:
  commit each session and stop, then one cut of the whole backlog at the end.
- 2026-09-11: **The engine takes each map file separately, so the unit a map
  write reaches is the campaign.** Vanilla's `norman_prologue` ships its own
  `map_regions.tga` and reads the base `descr_regions.txt`. Anything written to
  `world/maps/base` asks `campaint.map_campaigns` which campaigns see it and
  which copy of each file each one reads. B1's crash was the base record
  written and a campaign's own copy not.

## 22c - a campaign's own map (2026-09-11)
Taken straight after 22b, on the user's word, as the follow-up 22b flagged:
the map screen and ✓ Check still read world/maps/base for every campaign.
Committed and not released.

**Measured first:** five campaigns ship map files. The DaC and Reforged ones
ship only `map_FE.tga`, vanilla's prologue eight layers, and Reforged's
Fellowship campaign all twelve. On the base map, ✓ Check named the base
`descr_regions.txt` nine times for Fellowship.

**Built:** `Registry.map_for` behind every read route and the fact table, the
layer each row is drawn from, findings and fixes naming the campaign's own
file, and the brush refused, with the reason and where to go, where it would
paint a map that is not on the screen. Rendering the paint panel's error when
the brush is off was a gap found in the browser.

**Verified** on a scratch copy of Reforged with both campaigns: the swap, the
note, the refusal, an armed brush put down on the switch, and ✓ Check's file
names. The scratch copy was deleted and the scratch launch entry removed.

The full run afterwards was 99 suites: 95 pass, and the four that do not
are the DaC four, each on its documented number.

## 22b - resources and the snap (2026-09-11)
The second session of the Next set, on "continue next phase", committed and not
released. Upstream `sync` was up to date at 2740b0b. It closes D9, D10, G5 and
Phase 22.

**Measured first, on all four installed campaigns.** 2,813 resource lines:
where they sit (the header, every one), how each file groups them (Reforged's
imperial campaign by province heading, 410 of 413 in the province named; the
other three by name), what they name (their own mod's list, all of them), and
what they stand on (sea, impassable, a marker, a duplicate - each counted per
campaign). The Fellowship campaign ships its own map files; judged on them,
108 of its 222 resources are still in the sea, so the file was written for
another map.

**One writer, one search.** Resources went through 22a's plan with a `kind`;
the guard now keys every record on where it is filed, heading included. D10 is
`mapsnap.nearest` over four existing predicates, with a ⌖ Move button in both
panels. Localize is a ring from `cmapGoTile`. The view first took 1.8 s on DaC
(a duplicate search that walked the file per resource, and a snap that asked
methods per tile); a per-tile census and raw bytes brought it to about 100 ms.

**The drag.** Dragging a resource with the pointer in the browser did nothing:
17d's drag had never dropped, because the travel was only counted for a pan.
22a's check had called the drop function. Fixed, and the decision above says
what it means for the next check.

**Verified in the running app without touching the user's mods or log**, with
the scratch launcher and a scratch copy of Reforged's map and imperial
campaign: place, drag, relist under the other heading, ⌖ back from the sea,
Localize; four ◆ Log entries undone, and the file byte-identical to Reforged's.
The character panel's ⌖ button was checked too. The scratch copy was deleted
and the scratch launch entry removed.

The full run afterwards was 98 suites: 94 pass, and the four that do not
are the DaC four, each on its documented number.

## 22a - forts and watchtowers (2026-09-11)
The first session of the Next set, on "continue next phase", committed and not
released. Upstream `sync` was up to date at 2740b0b. It closes the first half of
D9: a fort or a watchtower can be placed on a clicked tile, dragged, changed,
filed under another province and deleted.

**Measured before a line was written, on all four installed campaigns.** Where
the 800 live (the region sections, never a faction block), what every section
carries (`farming_level 0` and `famine_threat 0`, all 241), how often an object
stands in the province its section names (393 and 352 of 400), what a fort type
is (a folder under some culture's `ambient_settlements`, for all 206 - but not
the culture's own folder), and what nothing does (stand on a settlement, share a
tile). Third Age Reforged has no forts and no sections, and its two campaigns end
on a `start of regions section` banner, which decided where the first section
goes. Each of those became either a rule with its count or a place in the file.

**One writer, byte-exact on every real line.** `stratobj.plan` does edit, add,
delete and move as one request, the way 16h and 16i do, with their guard
extended: every count but the one it changes, every settlement, every character,
every section's fields and the bag of the other objects must come back as they
were. All 800 of DaC's lines render back unchanged through it.

**Three ways in.** The pin places, 17d's drag moves (the drop goes to the
panel, which plans), and a province's list edits and deletes. A click on a fort
opens it.

**Verified in the running app without touching the user's mods or log**, with
the scratch launcher from 21 and a scratch copy of DaC's data (the top-level
files, the base map, the imperial campaign and the `ambient_settlements` folder
names): a watchtower placed by the pin, dragged, pinned into another province
and refiled with the button, and one of DaC's forts deleted. The Log showed four
🏰 entries, and undoing them left `descr_strat.txt` byte-identical to DaC's. The
screenshots worked this time, once the window was showing. The scratch copy was
deleted afterwards and the scratch launch entry removed.

The full run afterwards was 97 suites: 93 pass, and the four that do not
are the DaC four, each on its documented number.

## The map hover panel said "no region" in the user's browser (2026-09-11)
Reported after 21 with a screenshot: over most of Third Age Reforged the hover
panel said "no region", and its ground row read `rgb(0, 65, 1)` - a colour no
table names, one step off dense forest's `0,64,0`. Every tooltip in the in-app
browser was right. The layer PNGs carry no colour profile, so it was not colour
management of a tagged image; one-step noise on both channels is what canvas
anti-fingerprinting adds to `getImageData` (Brave's default shields, Firefox's
resist-fingerprinting, privacy extensions), and every answer on this screen is
an exact colour match.

**The fix removes the read rather than working around the noise.** The layer
route takes `format=rgb` and sends the raw bytes with the size in two headers
(`campmap.layer_rgb`); `cmapFetchLayer` keeps them as `L.raw`, the drawing
canvas is written from them with `putImageData`, and all seven places that read
pixels - the tooltip, `cmapRegionAt`, the outline, the mask pass, the height
ramp, the query colouring and the paint write - read the bytes through
`cmapRawOf`. Verified in the app with `getImageData` patched to add that noise:
80 of 80 provinces named, zero canvas reads, and tile 323,81 read `0,64,0`.
`test_maplayers.py`'s node canvas now throws on any read, and a new check holds
the raw bytes equal to the PNG's pixels on every layer of both installed maps.

**↺ Reset**, asked for in the same message: the map's toolbar puts the layer
stack, its switches, the markers, the query panel and the zoom back to how the
screen first opens and saves that, keeping saved views, the campaign and any
unsaved paint. Tested in the app and the user's own `map_layers` put back after.

## 21 - the faction audit and the raw text editor (2026-09-11)
The third phase of the same sitting, on "proceed with next phase", committed
unreleased under the 2026-09-11 instruction. Upstream `sync` was up to date at
2740b0b. It closes D6 and D11, and with them the Now set: 3.1.0 is
feature-complete.

**Measured before it was classified.** A scratch census of both installed mods
came before a line of `factionaudit.py`, and it moved three of Demir's calls:
the off-map navy, the populace and the standing rules are notes (real factions
in a working mod go without them), the accent is a gap (all 61 factions have
one), and "an owned unit with no skin for its faction" was dropped outright -
seven to seventeen of them per faction in Third Age Reforged, which plays. The
same census found that a faction missing from a campaign is ordinary (Fellowship
leaves out fourteen) and that the rule worth checking is the pairing: a block in
`descr_strat.txt` always has a win record, in all four campaigns installed.

**One refactor, small on purpose.** The clone's per-job loop became
`factionclone.clone_file`, and `ClonePlan` gained an `action`, so the repair is
the clone's own cloner, write, backup and undo with a different log line. The
two clone suites (64 and 30 checks) passed unchanged after it.

**Two things the first draft got wrong, caught in the browser.** "Copy all"
copied notes as well as gaps, which on Divide and Conquer's `papal_states` meant
1,614 skin records into the modeldb; it copies gaps only now and a note has its
own button. And the raw plan's preview listed eight lines either side of a
one-line change, because the slice was not bounded by the hunk - the counts were
right, the preview was not.

**The raw editor's splice was specified by its tests.** The first version gave
an edited line the file's commoner ending; the suite's mixed-file case said a
line rewritten in place should keep its own, and it does now. Every text file in
both installed mods reads and writes back byte for byte.

**Verified in the running app without touching the user's mods or log.** A
scratch launcher (patched config paths, a scratch mods folder with Third Age
Reforged's text files copied in and The Shire taken out of the accents) served
the real server on another port. The audit found the planted gap, the Copy
button planned and wrote it, the Log's undo put it back, the Raw text box wrote
the same line back by hand - leaving the file byte-identical to the original -
and a save over a file changed behind the box was refused with a Reload button.
Against the real Divide and Conquer only reads and plans were made. Screenshots
timed out (the window was hidden), so every check was read off the DOM.

**One process slip, recorded so it is not repeated.** A `git stash` to compare
prose-check counts ran while the background suite was running, taking this
session's edits to tracked files out from under it for about two seconds. Any
suite that failed in that window was re-run alone before being believed.

The full run afterwards was 96 suites: 92 pass, and the four that do not are
the DaC four, each on its documented number, so nothing needed re-running.

## 20c - labels, and picking a tile (2026-09-11)
The second phase of the same sitting as B1, done on the user's word after B1
closed, and committed unreleased under the same instruction. Upstream `sync`
first, as the rule asks for a phase on the map screen: up to date at 2740b0b.

**Browser only.** `web/js/maplabels.js` and `web/js/mappin.js` are new, the
map screen, the people panel, the events panel and the preset reconciler each
gained a few lines, and no Python module changed. That is why both items are
tested in node rather than through a route.

**The label layout was measured before the screen was.** `clnLayout` is pure,
so the suite runs the real one over every installed map's settlement table at
1, 2, 4, 8, 16 and 32 px a tile and checks every placed box against every other
box and every marker. It passed first time on all three; the numbers are in the
archive write-up. What needed a second look was cost: 42 ms on Divide and
Conquer at the smallest zoom in node, which is a wheel tick. It is only asked
for on a zoom and never on a pan, and in the browser it came in at 31 ms fitted
and under a millisecond from 8 px up, where the grid hash has little to do.

**One bug caught before it shipped.** The pin's button went out with a
single-quoted `onclick`, and `esc` does not escape an apostrophe, so a sentence
like "Denethor's tile" would have cut the attribute short. Double quotes now,
with the JSON's own quotes escaped, and a check that parses the attribute back.

**Verified in the running app on Divide and Conquer.** Labels named 19 of 198 at
the fitted zoom and all 198 at 8 px, the toolbar count said so, and a pan did
not re-run the layout. The pin was driven with real pointer events on the
canvas: pressing Denethor's ⌖ armed it, the banner and the corner readout said
what it was waiting for, the click wrote 325, 217 into his form and left the
selected province selected. That edit was only planned and then dropped, and
`descr_strat.txt` on disk was not touched. The labels switch was put back off in
the user's settings afterwards, as it was found.

## B1 - a new province in every campaign that reads the map (2026-09-11)
The first session after the user's instruction that **nothing is released
until the roadmap is finished**, so it opened by committing the two held beta
fixes (flush-left `descr_regions.txt`, cross-row TGA RLE) unreleased, and
closed with a commit and no cut.

**The session's finding is that B1 was filed as the smaller half of itself.**
"The wizard does not write `descr_strat.txt`" was true, and the log's first
complaint was not about that: `cannot find this pixel colour(8,8,8) in the
region_db`, with 8 8 8 the wizard's first suggested colour. The game had the
pixels and not the record. Measured on the three installs, the engine takes
each map file separately - vanilla's `norman_prologue` has its own
`map_regions.tga` and no `descr_regions.txt`, Third Age Reforged's Fellowship
has its own of everything including `map.rwm` - so a campaign can read the
base pixels through a record file of its own, and the paint tool only ever
wrote the base one. `campaint.map_campaigns` is that question asked per
campaign, and every campaign-side write B1 added goes through it.

**The settlement writer was measured before it was trusted.** Run over all 133
faction blocks of the six installed campaigns it passes its own guard every
time: one more settlement, every other block byte-identical, landed in the
faction it was given. The first draft copied DaC's blank line before its
buildings into a block that has none, which read as a stray gap before the
closing brace; the template's trailing blanks are trimmed now. The population
is the median of the file's own villages - 452 and 586 on DaC's two campaigns,
400 and 618 on Third Age Reforged's, 800 and 1,200 on vanilla's - rather than a
constant.

**Two claims in the filed item were checked and one was softened.** "`slave` is
not a legal value for the creator faction" could not be proved - it is a
faction, and nothing here reads the engine's rule - so it is a warning with the
measurement beside it: 0 of the 509 records on the three installed maps use it.
And G2 was marked "moved into B1"; B1 gives a NEW province a music type, which
is half of G2, and changing an existing one's is still not on the region form.

**Verified in the running app**, on Divide and Conquer: the wizard's pickers
read 31 creators out of `descr_sm_factions.txt` with their localised names, 31
owners with the rebels preselected, 16 music types, and name both campaigns as
the ones that will be written; a blank creator is refused with its own
sentence. The record was opened and cancelled, and nothing was saved to the
real mod.

## 20a - three layers, read properly (2026-09-10)
`mapvocab.RIVER_CODES` and two helpers beside it, `campmap.HOTKEYS` out with
every layer in the manifest, `mapcheck` reading the tuple rather than keeping
its own, `cmapMask` widened from a hide set to three transforms, two controls
and a key badge on the layer panel, and `tests/test_maplayers.py` (36 checks).
Cut as **beta 2026-09-10** and no 2.x - all three items are on the map screen.

**The item that changed shape under measurement was T2.** TWMapReader says the
heights should be drawn as transparency, darker meaning more transparent, and
the obvious implementation is one line: alpha is the grey. It was written, and
then the layer was measured before it was believed. Land on Divide and Conquer
runs 1 to 255 but **half of it is under 32**, and a quarter is under 19; Third
Age Reforged is the same shape at 31 and 19. So the obvious version draws 52%
and 53% of the two continents at under 13% alpha, which is a layer you tick and
cannot see. What ships is the land's own cumulative distribution: a tile's alpha
is how much of the land is no higher than it. Still monotonic, so the reference's
rule still holds - darker is still more transparent - but spread over the heights
the map has. The median tile goes from 12% to 50%.

**Half of this suite runs in node, and that is new.** Two of 20a's three items
are arithmetic in the browser, and the two ways of testing that in this project
were both bad: reimplement the ramp in Python and test the copy, or assert
nothing and call it a browser feature. The third way turned out to be free -
`campmap.js` has no top-level side effects, so `vm.runInContext` loads it into a
bare V8 with a `document.createElement` that returns a byte array, and the real
`cmapMask`, `cmapHeightRamp` and `cmapRiverKeys` run on pixels the suite wrote.
The real maps' heights go in through `campmap.tile_view`, so they are the pixels
the browser is really served. The cross-check that made it worth doing: the
browser's own count of the river tiles it drew and `campmap.layer_legend`'s
census of the same file both say **5,466** on Divide and Conquer.

**T11 cost two keys and the toolbar had to say so.** Ten layers and ten number
keys leaves nothing for 16c's Fit on `0` and 1:1 on `1`, so those are Shift+0 and
Shift+1 now. The digit is read off `e.code` rather than `e.key`: shifted, the top
row prints `!` and `)` on a US layout, and on AZERTY the unshifted key prints `&`
before it prints anything else. `e.code` is the physical key, which is what
somebody looking at their keyboard means by "the number keys".

**The thing T11 is actually for was checked rather than assumed.** With the
pointer resting on tile 227,183 of Divide and Conquer, pressing `3` turned the
ground types off and left the hover tile, the corner readout and the tooltip
naming that tile on all ten layers identical. That is the author's own stated
reason for the item - switch a layer without losing the mouse position - and it
holds because `cmapMode` and `cmapToggleLayer` repanel the side column and
nothing else.

**A control that appears to do nothing was found in the browser, not in a
test.** Ticking `Height as transparency` with the default draw order changes
nothing on screen, because the heights sit at order 2 and the ground types at 3
and something opaque is still painted over them. The row now names the layer
doing it and offers a `Put it on top` button. It does not move the stack itself:
the draw order is one of the three things this screen keeps between sessions, and
a control that quietly rearranged it would be taking a habit away to make its own
feature look better.

**Measured in the browser with all three on**, on Divide and Conquer. The clock
in this browser is coarsened to 0.1 ms, so a single frame is not resolvable and
each of these is a batch of a thousand timed together and divided - worth knowing
before anybody tries to reproduce them one frame at a time:

    a pan frame     0.0093 to 0.0159 ms, zoom 0.4x to 64x   (16c: 0.02 to 0.18)
    a hover step    0.0375 ms                               (16c: 0.046)
    the composite   0.021 ms                                (16d: 0.015)
    the river mask  4.76 ms      on a tick, once, cached
    the height ramp 6.99 ms      two passes over 248,370 tiles, same

## 19b - rename, and follow it (2026-09-09)
`unittransfer/renames.py` (new), `web/js/renameui.js` (new), one handler and one
POST pair on `server.py`, a `rename_modeldb` built on `modeldb`'s existing span
reader, `Rename` on the region panel's two locked fields, `Rename slot` on the
Factions screen, and corrections to three refusal strings that were saying
something untrue. `tests/test_renames.py` (56 checks) is new. Cut as **v2.2.3**
and **beta 2026-09-09b**.

**The session started with a measurement rather than with code**, and it is the
reason the module looks the way it does. Two scripts walked every `.txt`, `.lua`
and `.xml` in both installed mods looking for every region name, every settlement
name and every faction slot as a whole token, and counted the hits per file. The
answer split three ways:

* **Region names are a closed set.** 198 names in Divide and Conquer and 199 in
  Third Age Reforged, appearing in fifteen files and twelve, every one a campaign
  or base map file. Nothing accidental at all.
* **Settlement names are not.** Sixty files in Divide and Conquer, 4,145 hits in
  `export_descr_buildings.txt` alone from 27 names, 2,384 in a modeldb text dump.
  Almost all coincidence.
* **Faction slots are worse.** 93,437 hits in one file, and `united`, `scripts`
  and `slave` are English words.

That is what settled the architecture: a rename asks each *file* which of its
*lines* may hold a name of this kind, through the module that owns it, and
rewrites the token only there. The example that would have been a real
corruption is `Eregion`: it is a settlement in Divide and Conquer AND a hidden
resource on the flags line of twenty other regions in the same
`descr_regions.txt`. A token walk over that file would have rewritten all twenty
and every test the project owns would still have passed.

**The measurement also caught a false sentence in the code.** Three places -
`campmap.plan`, `codeview._regions_parse` and the panel's `CMAP_LOCKED` - said
`descr_strat.txt` points at a settlement's name. It does not: a settlement block
carries `region <province>` and never its own name, and every whole-word hit in
either mod's `descr_strat.txt` is a unit type, a portrait, a character label or a
comment. `_find_strat` returns `{}` for the settlement subject and the test
asserts that against every campaign in both mods. Same shape as 19a's
`NAME_SECTIONS`, in prose instead of a parser.

**The other correction went the other way: `factionclone.REVIEW_FILES` is a
clone's list, not a rename's.** The first cut inherited it wholesale and left
traits, ancillaries, prebattle speeches, missions and guilds unrenamed, which is
wrong: a clone must invent a trait or a speech and a rename must not, because the
condition already exists and already means this faction. Those five became sites,
read through an `operand` rule that follows the tail of a `Condition` / `and` /
`relationship` line. The boundary rule already excludes `Trait Fearssicily` and
`Combat_V_Faction_Sicily`, which is what made the wider rule safe.

**Two shapes needed their own rule and are worth remembering.**
`export_descr_buildings.txt` opens its lines with `recruit_pool` and puts
`requires factions { … }` most of the way along, so a keyword read off the front
of the line found none of its 424 clauses - hence `_spans_braced`, which finds
the clause wherever it sits. And `text/expanded.txt` writes the slot in UPPER
CASE inside every key, so the replacement is upper-cased by `RULE_CASE`; writing
the slot back as typed would have given the faction thirty `EMT_` keys the engine
looks up in capitals and does not find.

**Performance came from one line.** The whole-mod "also writes this word" scan
reads tens of megabytes; looking for the substring in the raw bytes before
decoding anything is what keeps a preview under a second on a warm mod.

**Undo of a move** is the pair `transfer.undo` already had: back the source up
(so it can be restored), record the destination as created (so it is deleted),
then unlink the source. Nothing new was needed for the faction art.

**Verified in a running browser** on both installed mods: the region panel's two
Rename buttons, the Factions screen's Rename slot, the plan report with its file
table and its campaign-script scroll box, and a refusal (`Sicily` as a slot). The
write and undo paths are covered by `tests/test_renames.py` against a copy of a
real mod rather than against the user's installed one.

**Left undone, deliberately:** the campaign script, by the plan's own ruling;
`descr_names.txt`'s `settlements` pool, which is a pool of words rather than a
pointer at one settlement; and G4 and D1, which are still in Later.

## 19a - the keys a new record needs (2026-09-09)
`unittransfer/namekeys.py` (new), one handler and one POST pair on `server.py`
plus the names block riding on `/api/map/region`, a correction to
`minorfiles.NAME_SECTIONS`, two additions to `stratchar.Vocabulary` and a second
finding on `check_pool`, the loc write folded into `campaint`'s wizard save,
three panels in `web/js/` and `tests/test_namekeys.py` (55 checks). Closes D4 and
D5. The reasoning is in `ROADMAP_ARCHIVE.md`; what a later session would not
otherwise find out is here.

**Read the references before believing a parser that has never failed.**
`minorfiles.parse_names` has been right about `descr_names.txt` since Phase 11
and shipped a bug the whole time: the file has a fourth section, `surnames`, and
`NAME_SECTIONS` listed three. Only one faction in one installed mod uses it -
Third Age Reforged's `dolguldur`, one name - so no round-trip test could catch
it: the file still came back byte for byte, it was just described wrong. What
found it was a coverage measurement made for a different reason (every pool name
against `text/names.txt`) turning up exactly one token with no key, and that
token was the heading. Demir's `parseDescrNamePools` and TWMapReader's
`TwDataReader` both name all four sections.

**A localisation file is two files.** Every `{key}value` write in this toolkit
has to recompile the `.strings.bin` beside it, because that is the file the game
reads - and the backup has to take both, or an undo restores the text and leaves
the game showing the new words. `namekeys._write_loc` is the one place that does
it and it takes the caller's own `keep` closure, which is what let the paint
tool's save adopt it without opening a second backup set.

**One save per file, except when one act spans several.** 18a's rule stands and
the region panel keeps it - the name boxes are a third file, a third Save and a
third undo, exactly as the mercenary pool is a second. Creating a province is
the other case: the layers, the record and the name are one act, so they are one
backup set. The distinction is whether an undo of half of it would leave the mod
in a state nobody asked for, and for a created province it would.

**Three things measured that are worth not re-measuring.** Every region and
settlement in both installed mods has a line in the names file (400 keys in
Divide and Conquer, 398 in Third Age Reforged), so a missing one is ours. Every
character in both campaigns has a **one-word** name - 305 and 246 of them - and
every one of those words is in a pool, so the two-part first-name-plus-surname
form the references model is unexercised by any real file and is supported on
their word. And a name splits on **spaces, never underscores**: the pool holds
`The_Dark_Lord` as one entry.

## 18b - events and disasters (2026-09-07)
`unittransfer/campevents.py` (1,243 lines), two GET routes and one handler on
`server.py`, one rule on `mapcheck.py`, two categories on `mapquery.marker_view`,
two readiness rows in `modfiles.py`, `web/js/campevents.js` (649) with a panel
on `campmap.js`, two glyphs and two labels on `campmark.js`, plus
`tests/test_campevents.py` (82 checks). Closes M3 and M4, and with them Phase 18.
The reasoning is in `ROADMAP_ARCHIVE.md`; what a later session would not
otherwise find out is here.

**The mods are not always the arbiter.** Both installed mods ship
`descr_disasters.txt` at **0 bytes** and a `descr_events.txt` that is empty or a
comment banner, so the usual "measure it on Divide and Conquer" had nothing to
measure. The game's own unpacked `data/` is on this machine at
`<mods>/../data`, and its two copies are full, working and self-documenting -
`descr_disasters.txt` explains its own keys in its header and `descr_events.txt`
lists the event categories in its. **Look there before concluding a format
cannot be checked**; it is also how the `event.position` rule got a real fault
to find. `tests/_realmod.MODS.parent` is the path.

**The reference tool's docstring is not the vocabulary.** `disastersParser.jsx`
carries the disaster type list, and `campaignEventsParser.jsx` reuses it as the
*event* category list. It is wrong in both directions: it omits `counter` and
`emergent_faction`, which the game's own file header names, and it offers
`flood`, `storm`, `dustbowl`, `locusts` and `horde`, which no `descr_events.txt`
on this machine uses. A census over every copy of the file took one line of awk
and settled it: 26 `historic`, 4 `earthquake`, 5 `plague`, nothing else.

**A value can be the thing with no evidence, not just a file.** The locked
decision has always been read as "a check needs its vocabulary file". Vanilla
writes `region the sea` in two disaster blocks and `the sea` is not in
`descr_regions.txt`, so a region rule with a perfectly good vocabulary would
still have reported the shipping game as broken. `campevents.SEA_REGION` is the
exemption, and it is worth knowing the decision has this second shape.

**A repeated key needs two descriptions of one edit.** Making a list of
`climate` lines say `[sandy_desert, semi_arid]` when it said
`[sandy_desert, rocky_desert, semi_arid]` is best written to disk as "rewrite
line 2, drop line 3" - the smallest diff - and is unreadable said that way in a
dialog, where it becomes "rocky_desert renamed to semi_arid, then semi_arid
removed". `campevents._list_changes` computes the multiset difference for the
human and lets the splice do the positional thing, and collapses one-out-one-in
to `frequency 20 -> 25`. Any future repeatable-key editor wants both halves.

**`kb.read_text`, never `Path.read_text`, in a test that compares bytes.** Three
checks in the new suite failed on the first run for this and nothing else:
`Path.read_text` turns `

` into `
` on the way in, so a file that really was
byte-exact compared unequal. The module was right; the test was reading it
wrong. `keyblock.read_text` exists for exactly this and the suites that came
before this one all use it.

**Two one-second timing bars are load-sensitive on this machine**, and neither
is 18b's 9 ms rule. `test_mapcheck`'s rule-set bar measured 653 ms and 1,295 ms
in two runs back to back and 968 ms with the new rule stashed out; its dominant
cost is `layer.colour_cap` at 633 ms on Third Age Reforged, which predates this
phase. `test_mapquery`'s warm fact-table bar is the other, and it is the wider
spread of the two: Divide and Conquer lands anywhere from 98 to 743 ms against
a 1,000 ms limit, and nothing in 18b is on that path. Both fail when anything
else is using the disk. Re-run either idle before believing it.

## 18a - four files nobody could edit (2026-09-07)
`unittransfer/guilds.py` (620 lines), `unittransfer/campfiles.py` (700), the
`guilds` code-view kind, six routes and two handlers on `server.py`, four
readiness rows in `modfiles.py`, `web/js/guilds.js` (400), a section on
`stratcamp.js`'s faction tab and a picker on `campmap.js`'s region panel, plus
`tests/test_guilds.py` (62 checks) and `tests/test_campfiles.py` (76). Closes
M5, M6, M13 and G3, which is all of Phase 18a. The reasoning is in
`ROADMAP_ARCHIVE.md`; what a later session would not otherwise find out is here.

**Measure the scope before building it.** Two of the four items were described
wrongly in the roadmap and both would have produced wrong code:
`descr_faction_movies` is `.xml` in the campaign folder, not `.txt` under
`data/`; and `flatrecord.py` covers exactly one of the four, not three. Ten
minutes of `find` and a Python one-liner over both installed mods caught both.

**The bug 18a found in a module it was not touching.** `triggers.parse_text`
ended a trigger on any line whose head word was in `BLOCK_ENDERS`. In
`export_descr_guilds.txt` the effect lines are `Guild <name> <scope> <points>`,
so every one of the 154 guild triggers in Third Age Reforged ended at its own
first effect and all 282 effect lines were filed as definitions. Nothing had
ever noticed because the EDCT and the EDA use `Affects` for effects and `Trait`
/ `Ancillary` for definitions - two different words. The rule that fixes it,
`DEFINITION_WORDS = 2`, was written only after counting: 1,850 of 1,850 real
`Trait` and `Ancillary` lines are two words, and the guild file is 21 two-word
definitions against 507 four-word effects.

**`keyblock.sub_tokens` cannot write a variable-length list.** It walks the
tokens already on the line and substitutes into them, which is right for the
fixed columns it was written for and silently wrong for a `regions` line: moving
a province OUT of a pool left every province past the new end of the list still
on the line. `campfiles.set_regions` owns the whole tail of the line instead.
The suite has the case as "and TAKES IT OUT of the old one - the short-list
case", because it passed the naive way for the first province and only failed
for the last.

**What a two-step move does not restore.** Taking a province out of a pool and
putting it back does not rebuild the file byte for byte - it comes back at the
end of the `regions` list, because the file records no position for a province
within a pool. The test asserts membership and "one line different", not bytes.
Asserting bytes there would have been asserting something the format does not
promise.

**What the checks found in shipped mods.** Divide and Conquer awards guild
points to `avengers_guild` (24 trigger lines) and `thiefs_guild` (8) and
declares neither, so those points go nowhere - the exact fault `buildings.py`
has been able to see the shadow of since Phase 12. Third Age Reforged's
`gwaith_i_mirdain_guild` has `levels 1000000 250`: two thresholds instead of
three, counting downward. Four findings across both mods and not a flood, which
is the bar every check in this toolkit is held to.

**`all` and `this` are engine words.** Both mods write `Guild all s 10` and
`Guild this o 1` and neither declares a guild by either name, so the
"undeclared guild" check skips them. Without that it reports 47 findings about
words the engine owns. There is no ground-truth document for this in the repo -
`Reference/` is not checked in - so the exemption rests on the measurement and
says so in the source.

**The scope letter has three values, not two.** `s`, `o` and `a`: 272, 188 and
47 uses. The reference tool's parser documents `s` and `o` and defaults to `o`,
which would have rewritten all 47 of the third kind on the first save.

**Four screens, four files, four saves.** 17f's ruling did the work here without
argument: the faction tab is now `descr_strat.txt`, `descr_sm_factions.txt`,
`campaign_descriptions.txt` and `descr_faction_movies.xml`, each with its own
Save button, its own backup set and its own undo entry. The region panel is
`descr_regions.txt` and `descr_mercenaries.txt` the same way. Combining the
screens must not combine the writes.

All four screens were driven in a running browser on Third Age Reforged, not
only asserted in a suite: the guild list and its findings, the Code View with
its two-way binding, the shared Phase 7 trigger builder over guild triggers, the
mercenary picker with its dirty state, and the menu-text and movie sections on
the faction tab. The blurb box turned up one wording bug that way - it shows
real line breaks because `stringsbin` unescapes `
` on the way in, and the hint
under it said the opposite.


## 16k - the strat preview and the `.cas` decoder (2026-09-05)
`unittransfer/cas.py` (752 lines), three routes on `server.py`, a strat branch
through `web/js/viewer3d.js`, the picker in `web/js/stratview.js` (124), and
`tests/test_cas.py` at **45 checks, all passing**. Phase 15 said a `.cas` was a
second job the size the `.mesh` was, and it was.

**A `.cas` is a chunk list, and the meshes are one chunk kind of five.** No
single vertex pool and no single object: a settlement is three named meshes
with a material each, and vanilla's northern castle is its walls, its buildings
and a faction banner. Chunk sizes are absolute, so the chain has to land
exactly on the end of the file, and on **472 of the 484 models installed** it
does.

**Every file carries all five chunk kinds, the empty ones included**, which is
what made the rest readable: a static model still ships an empty *skinned*
chunk and a skinned one an empty *static* chunk, so the two trailer lengths
come off a 16-byte chunk rather than out of a guess.

**The header is two bytes off the 32-bit grid and two RGB triples are why** -
six bytes of colour among the 32-bit fields, then two pad bytes to put the
parent table back. The check that it is being read where it really is: the
parent table reads as a skeleton, `bone_pelvis` under Scene Root and the three
cloak bones in a chain of their own.

**The material index was nearly missed.** Between a mesh's indices and its UVs,
0 in three quarters of all meshes, and it would have passed for padding -
except that a settlement has three meshes and three materials and nothing else
in the file says which wall gets which texture.

**A `.cas` is painted from one sheet and its UVs are not doubled.** That is the
plain difference from a `.mesh` and the thing habit would have got wrong, so
the draw loop binds per group and `v3Apply` asks `v3.cas` before it halves u.
The viewer is otherwise Phase 15's, unchanged: `cas.as_mesh` lays the scene's
meshes into one pool and `geometry_payload` serves it without knowing what a
`.cas` is. The framing is the exception, and the file settles it - a person has
a skeleton and a building does not.

**Twelve files do not decode and each says why by name**: six stamped version
2.19 or 2.23, three Third Age settlements whose own chunk size points past the
end of a chunk, two zero bytes long, one a material chunk a byte short. None is
a model read wrongly and kept. A chunk that goes wrong loses that chunk and not
the file, which is why `se_fort.cas` names its `CaozSceneCustomAttribNode`
instead of dying on it.

Also here: `mesh.probe_bytes` took a `.cas` to be the single float 3.2 and so
called the 128 files stamped 3.18 or 3.21 not a model file at all; it takes the
range now. And `tests/_tmp` sweeps the suite's temp folders up - seventy-five
of 173 `mkdtemp` call sites never removed what they made, about 37 GB by today.

## 16j-2 - a faction's campaign entry, and the win conditions (2026-09-05)
Two more saves on `stratcamp.py` (`create` and `delete`, taking it to 1,681
lines), `winconds.py` (781), two more tabs on `web/js/stratcamp.js` (753), three
more routes on `server.py`, and `tests/test_stratcamp.py` at **107 checks, all
passing**.

**The gate: a faction made and then unmade leaves the file byte for byte as it
was** - the block, its blank separator, its place in a roster, its own diplomacy
rows and every other faction's line that named it - on all three installed
campaigns.

**It is built on `factionclone`'s ruling rather than against it.** Phase 11's
cloner does twelve files and says why `descr_strat.txt` is not one of them: two
factions cannot start in the same city, so there is no campaign entry to copy.
So a new faction gets the donor's AI, label, purse and diplomacy and **nothing
else** - no settlement, no character, no coordinate - and the plan says so:
that is the shape vanilla's Mongols and Timurids already are, which is why it is
a warning and not a refusal. 16h hands it a city; 16i hands it a general.
Deleting refuses while the faction still holds anything and names what it holds.

**The guard stopped being a diff.** Every declared run now carries a third
number - how many lines go back in where those came out - and the two files are
walked side by side. A whole-faction save touches the roster on line 4 and the
diplomacy section on line 10,800, so there is no small middle to trim to and
`difflib` took **four seconds** over it; the walk is linear, exact, and does not
have to guess which of several equivalent places a blank line was meant to go.
**113 ms** on the largest campaign installed.

**`descr_win_conditions.txt` was the last file in the campaign folder nothing
could edit.** 16g reads it; `winconds.py` writes it, as the fourth file to be
lines plus an index over them. Two things it is built on: **`short_campaign` is
a switch, not a line**, and computing which line carries it off the first
*stated* slot rather than the first *written* one put two of them in one record;
and **`hold_regions` with nothing after it is a real line**, which 45 of the 74
real short campaigns write, so the switch stays on it when its provinces go.
Vanilla's 21 comments survive an edit, the `;take_regions 35` included.

**Name pools needed nothing.** `descr_names.txt` is already read and edited by
`minorfiles.py` and already cloned per faction by `factionclone.py`.

## 16j-1 - the campaign's own settings, written (2026-09-05)
`stratcamp.py`, `web/js/stratcamp.js`, three routes on `server.py`, and the
first half of `tests/test_stratcamp.py`. What is left at depth zero once 16h has
the settlements and 16i the people: the campaign header, the three rosters, the
diplomacy section, and a faction block's own scalars. **Five saves and one
endpoint**, because in the file they are one file.

**The gate: all 99 faction rows of the diplomacy matrix across the three
installed campaigns re-render byte for byte** - the three tabs after `hre,`, the
five spaces before Third Age Reforged's `1.00`, its habit of restating that
value in front of every target, and the tab left hanging off the end of the
line.

**A standings line is a list of pairs and the value is sticky**, and that had a
bug under it. `faction_standings <who>, <value> <faction>[, <value> <faction>]…`
- a target with no number in front takes the last one stated. Vanilla never
repeats the value (46 lines of 46), so the old reading was right there by
accident; Third Age Reforged repeats it on nearly all of its 204, so Sicily held
an opinion of a faction called `1.00` and its opinion of Milan was gone.

**A row's lines are its shape, not just their whitespace.** Grouping the cells
by value and writing one line each rewrote 13 rows nobody had touched: vanilla
puts Egypt's two -0.6 opinions on separate lines and Third Age Reforged gives
the Aztecs twelve lines all reading -1.00. Each existing line keeps what it
still has, an emptied line leaves its slot for whatever moved into that value,
and the file's own order of `allied_to` and `at_war_with` wins.

**One header word was being dropped without a word.** Third Age Reforged writes
`marian_reforms_activated`, which the engine does not read, and the campaign
header is the only region of the file where an unrecognised line has no open
block to record itself on. `campstrat` reads it now; `stratcamp` reports it as
the dead line it is.

## 16i - characters, armies and the family tree, written (2026-09-05)
`stratchar.py` (1,480 lines), `web/js/stratchar.js` (575), three routes on
`server.py`, and `tests/test_stratchar.py` at **86 checks, all passing**. The
gate is 16h's on a bigger record: **479 character blocks across vanilla's two
campaigns and Third Age Reforged re-render byte for byte**, tabs, trailing
spaces and the comment somebody left on a regiment included. Edit, add, delete
and move are one request with a different `action`, because in the file they are
the same edit.

**Built on 16h rather than beside it.** Eleven helpers in `stratedit.py` were
promoted out of the private namespace and imported here rather than written
again: the line rewriter that keeps an indent and a comment, the assembler, the
span mover, the serialiser, the finding shape.

**A character block already ends on the blank line after it**, which a
settlement block does not: 216 of vanilla's 216 spans and 245 of Third Age
Reforged's 246 end on their own separator, so a move is a straight slice. The
suite proves it the strong way: same line count, same multiset of lines, every
other line identical in order, and the block that lands byte for byte the block
that left.

**The bodyguard-first rule is vanilla's habit, not the engine's rule.** It was
going to be a refusal. Third Age Reforged has **213 characters with an army and
only 14 holding a `general_unit` anywhere at all**; 199 lead armies with no
bodyguard, and it plays. Warning, with that number on it, and only when there is
an EDU on disk. **The attribute is read, never the name**: that mod calls 19
units Bodyguard and marks 6, so a check that went by the word would clear its
Gondor, Arnor, Dunedain, Lindon and Mithril Bodyguards without a murmur.

**The family constraints are real and real files break them.** A living parent
sixteen years older than a child: vanilla breaks it once, on Egypt's Al-Zahir.
Children oldest first: twice, on Philip's four and Heinrich's three. Ages are
only comparable between the living, because a dead ancestor's `age` is the age
they died at. All warnings, as are a second leader, a family line naming
somebody who is not in the faction, and two characters of one name - which five
of Third Age Reforged's factions have, and which matters because a `relative`
line addresses people by name and nothing else.

**Fatal is what the engine's vocabulary has no room for**: a type outside the
twelve, an age or coordinate that is not a whole number, a tile off the map, and
a unit, trait or ancillary the mod's own file does not declare, the last only
when that file is on disk.

**A new record is written in the shape of the one beside it.** The campaigns do
not agree on their own whitespace - a trailing space on 215 of vanilla's 216
character lines and 9 of the prologue's 17, and regiment padding from two tabs
to five - so separators are read off the nearest line of the same kind, and a
regiment is padded like every other copy of that same unit.

**Two things found by building it.** `character_record` carries a `current_heir`
that 16b's four leadership words did not cover, so three of Third Age Reforged's
records came back with no leadership at all; `campstrat` now names all six. And
`rewrite_line` was trimming trailing whitespace, which no settlement field had
and almost every character line does.

## 16h - settlements and buildings, written (2026-09-04)
`stratedit.py` (1,083 lines), `web/js/stratedit.js` (462), three routes on
`server.py`, and `tests/test_stratedit.py` at **85 checks, all passing**. The
exit criterion is 16b's promise, measured: **316 settlement blocks across
vanilla's two campaigns and Third Age Reforged re-render byte for byte**, with
no edits and again with their own building lists handed back.

**The ladder is one ladder and both kinds of settlement climb it.** `level` on
a `settlement castle` is written with the same six city words - vanilla has 14
castles at `level village` and 21 at `level town` - and the castle's own tier
is the level of its `core_castle_building`, not the word on the `level` line.
The picker offers the six and prints the castle tier beside them.

**The first settlement in a faction block is that faction's capital**, which is
what makes a change of owner a move rather than a rewrite. Nineteen of
vanilla's nineteen landed factions have theirs first: London, Paris, Frankfurt,
Leon, Venice, Palermo, Milan, Edinburgh, Constantinople, Novgorod, Cordoba,
Iconium, Cairo, Arhus, Lisbon, Cracow, Budapest, Rome, Tenochtitlan. The plan
says whose capital moves on both sides before it is saved.

**The EDB's settlement rules gate building, not starting.** Third Age Reforged
ships **432 of its 1,518 starting buildings below the `settlement_min` its own
EDB declares**, and **248 in the wrong kind of settlement** - 27 merchant
vaults, 25 conservatoriums and 24 docklands standing in castles - and it loads
and plays. Four of its settlements carry two or three levels of one line at
once. So all of those are warnings with the number beside them and never a
refusal. Fatal is only what the engine's own vocabulary has no room for: a
level off the ladder, a kind that is neither `city` nor `castle`, a population
that is not a whole number, and a `type` line naming a level the EDB does not
declare - the last one only when there is an EDB on disk to say so.

**The plan reads back what it would write.** Splice, re-parse, and run every
check against the tree that comes out, so a hand-edited block with a brace
missing is caught by the parse rather than by a rule written to expect it. A
guard then compares the two trees: any count but the building count that moved,
any roster or campaign global that changed, any other settlement whose text is
not what it was, and the save is refused naming what it did that nobody asked
for.

**Two objects, and they are not interchangeable.** The form is built out of
16g's fact table, which is a cache; the file the plan splices is re-read from
disk. That is what lets the panel ask for a whole plan on a 450 ms debounce
while somebody is still typing - a plan is 250 ms on the largest campaign
installed - so the findings under the form are the findings the save would
produce rather than a browser's guess, and no rule has a second copy on the far
side.

**`map.rwm` is not deleted here.** 16d deletes it because it writes
`descr_regions.txt`, which the compiled map is built out of. The campaign file
is not, and it is read fresh at every campaign start.

**Two things found by building it.** The building block's indent was being
taken from the settlement's opening brace when the block had no building to
copy the shape from, which is one level too shallow - every real file writes
`{` one level out from what it opens - so it now comes from the block's own
field lines. And `settlement_min` was almost written as a refusal; the 432 was
counted first, which is the only reason it is not.

## 16g - query, themes and information maps (2026-09-04)
`mapquery.py` (1,934 lines), `web/js/mapquery.js` (581), four routes on
`server.py`, and `tests/test_mapquery.py` at **90 checks, all passing**.
**24 filters**, three themes with political borders, and **93 colourings on
Third Age Reforged** - Geomod's nine fixed information maps plus one per hidden
resource, religion and trade resource that is actually on the map.

**One fact table, read by everything.** A filter, a theme, an information map
and an export are four views of the same handful of sentences about a province,
so they are joined once and nothing below `Facts` opens a file: 199 provinces
in 384 ms on Third Age Reforged and 108 ms on vanilla, cached per (mod,
campaign) on the registry and dropped when a campaign file changes on disk.
Every filter after that is a dictionary lookup, so a two-filter query over 199
provinces is 0 ms. Three small files nobody else in the toolkit read are read
here: `descr_sounds_music_types.txt`, `descr_mercenaries.txt` and
`descr_win_conditions.txt`.

**A rule with no evidence reports nothing**, carried over from 16f and measured
on the same map. The stock game keeps `descr_sm_factions.txt` and
`export_descr_buildings.txt` inside its packed data, so on vanilla the culture
filter is off *with that file named* rather than empty, and a query holding it
does not run it at all: under `all` it would empty the result and under `any` it
would quietly widen it. The building-tree filter survives the same absence,
because `descr_strat.txt` writes `type <line> <level>` and the line name is
already in the campaign file - 48 provinces on vanilla with no EDB on disk.

**A theme and an information map are the same object.** One `Colouring` builds
the payload, one function writes the TGA and one draws it. The browser
recolours the region layer it is already holding through a table keyed by the
region's map colour, which is the same operation 16d's `cmapMask` does, and the
border pass compares the GROUP a region is in rather than its colour - two
provinces of one faction get no line between them, and the screen and the
exported file agree about where a frontier is.

**Two colour rulings, both measured.** A faction keeps the colour
`descr_sm_factions.txt` gives it unless something on the map is already using
it: Third Age Reforged declares `england` as `0 0 0`, which is exactly the
settlement marker, and `france` as `37 37 37`, which at map size is the border
line. Nine of its twenty-nine factions are swapped for the fallback palette and
the legend says which and what each clashed with. And every magnitude map runs
along a three-stop ramp rather than two, because the mod uses farming levels 0
to 2 and a two-stop ramp put the whole picture inside a few units of the sea
behind it.

Exports land in the cache, never in the mod, in the shape of the mod's own
`map_regions.tga`, round-tripping pixel for pixel. Geomod's batch writes one
file per faction plus the map they are all on, from one fact table in one call.

**Two things found by building it.** `values_of` counted occurrences rather than
provinces, so a province with two vineyards made the count beside a filter's
value disagree with the answer that filter gave. And a resource is allowed to
stand **on** a settlement or port pixel, which the index does not answer for,
so the region that owns the marker answers instead.

## 16f - the validator (2026-09-04)
`mapcheck.py` (1,567 lines), `web/js/mapcheck.js` (387), four routes on
`server.py`, and `tests/test_mapcheck.py` at **82 checks, all passing**.
**30 rules**, each carrying the tool, manual or measurement that says it is a
rule, and each with a deliberately broken map under test that only it may
catch. The whole set runs on DaC in 609 ms and on vanilla in 120 ms.

**A rule with no evidence reports nothing.** The stock game's `data/` is packed:
`descr_climates.txt` is not on disk and neither is the region and settlement
name file. A checker that reads "no climate is declared" as "every climate
colour is undeclared" reports 11 faults, 55,755 tiles and 112 missing name keys
against the map that ships with the game and works. So a rule that needs a
vocabulary asks for it first and, when it is not there, puts a line in
`skipped` naming the file that would let it run.

**A finding is identified by what it is about, never by where it is written** -
the rule, the file and the thing, so inserting a comment above a finding does
not make it a new one. That is what makes the baseline real: `take_baseline`
stamps what a mod already had, those rows stay visible and counted, and only
what appears afterwards blocks a save.

**Vanilla found the bug the fix is named after.** Its `map_heights.tga` has 55
tiles painted pure black where `map_ground_types.tga` says land, and two of
them have a port standing on them: Nottingham's, and **Ragusa's** - the port bug
Geomod's manual names its debugger action after, shipped in the stock game.
`heights_black` is Geomod's own fix, 77 pixels over 55 tiles, and the picture
does not change.

Every fix writes through one backup set and one log entry, so the Log's Undo
puts it back byte-exact. The four marker rules exist once, in
`mapcheck.marker_faults`, which the paint wizard calls rather than copies.

## 16e - the paint tool (2026-09-04)
`campaint.py` (1,381 lines), `web/js/campaint.js` (871), nine routes on
`server.py`, `repixel` on `CampaignMap`, and `tests/test_campaint.py` at
**95 checks, all passing** on a map the suite writes itself and on vanilla's,
with six more per additional installed map. The map stops being a picture here.

**Python owns the bytes, and there is one set of them.** The browser draws a
provisional trail under the cursor and posts the pointer samples, once per
stroke rather than per pointer event; `campaint` expands them, snaps the colour,
refuses what must not be written, applies it to *the layer image the whole
server is already serving from*, and answers with the tiles that actually moved.
The browser throws its trail away and writes that answer into its own copy. So
the probe, the legend and the layer PNGs all show the unsaved map, and a
disagreement between the preview and the file cannot outlive one pointer-up.
`repixel` is the other half: the decoded image and its header stay, everything
derived from them goes, and the index, the sea mask and the adjacency are
dropped only when a layer that feeds them moved.

**Snapping is a name, not a colour.** A stroke on `map_regions.tga` sends the
region's NAME and the server writes that record's own RGB, so a province cannot
drift a channel, the palette for that layer is the region list, and the two
marker colours cannot come out of a brush at all. They are placed one tile at a
time by the wizard, and a stroke that would cover one skips it and says how many
it protected.

**A tile owns a rectangle, and the rectangles partition the layer exactly.**
`block()` is that rule, asserted pixel by pixel on all three grids - the `2W+1`
layers' leading row and column included, or nothing owns them and a painted
coastline keeps a one-pixel seam of the old map along two edges. The pixel the
engine samples is always inside its own tile's block, so what the tile view
shows after a stroke is what was painted.

**Unlimited undo, because a stroke is one colour.** Every tool writes a single
value per layer, so a stroke is a tile list plus one RGB rather than a bitmap
and the stack is pixel deltas in an `array("i")`. Undo is not "paint the old
colour back": the covered pixels were not all one colour, so the old value is
stored and restored per pixel, which is what makes it byte-exact rather than
plausible. Geomod has one level, Mylae one snapshot, Demir none.

**The water brush measures.** Demir hard-codes a triple per layer; the sea
colour on `map_regions.tga` is declared in no record, so it is whatever the
author used and vanilla and DaC do not agree. It is the commonest colour among
the tiles the engine calls sea, per layer, with the count on screen - vanilla
measures `(41,140,233)` / `(0,0,253)` / `(196,0,0)` from 20,012 sea tiles.

**Closed palettes where a table exists, open where a rule does.** Regions,
ground types, features and climates refuse a colour outside their vocabulary by
name; heights, roughness, fog and trade routes are magnitudes, so their palette
is the map's own colours and the rule is said on the screen.

**The wizard's steps are questions about the pixels.** How many tiles carry this
colour, is there a settlement pixel this region owns, is there a port - counted
every time. Marker ownership is Gigantus's cardinal rule, the same one the index
uses, with the pending region counted as a region; proximity would have reported
the city next door as this one's. Every painted layer, the new record and
`map.rwm` go into ONE backup set, so the Log's Undo reverses the whole save, and
a plan compares BYTES rather than stroke counts - paint and undo back to the
start and there is nothing to save.

**Two things found by building it.** A session holds the `CampaignMap` it
painted and the registry drops that object when a file the map was read from
changes on disk, so a layer edited in Photoshop under unsaved strokes ends the
session and every answer from then on says so - better than a fresh one
appearing silently. And vanilla's `map_fog.tga` does **not** re-encode byte for
byte: whatever packed it wrote a five-pixel literal where `_rle_row` starts a
run, so ours is 11,327 bytes against 12,009, pixel for pixel identical and
settled on a second pass. RLE has more than one legal packing of a row; the
guarantee is the shape and the picture, and `maptga`'s docstring and
`test_campmap` now both say that instead of claiming the packing.

## 16d - layers, legend, inspector (2026-09-04)
`campmap.py` (+560), `web/js/campmap.js` (834 to 1,455), a `regions` kind in
`codeview.py`, four routes in `server.py`, and `tests/test_campedit.py` at
**85 checks, all passing** over vanilla's map and DaC's. The screen stops being
a viewer here.

**The layer stack is remembered**, in `map_layers` on `/api/settings` - the
`pane_sizes` road. Per user rather than per mod: the ten layer codes are the
engine's own and mean the same thing in every mod there is. A saved order is
reconciled with the manifest rather than trusted, so a layer this build no
longer lists is dropped and a new one goes where the server put it.

**16c's one deferred item, answered by the legend.** `map_features.tga` is 97.7%
black on DaC and 96.5% on vanilla, black there means "nothing here", and ticking
it at full opacity therefore hid the map under a black sheet with a few rivers
on it. `layer_legend` censuses the layer the browser was served, names every
colour from the vocabularies and flags the one that means nothing; the browser
punches that colour out of its own copy in one 4.4 ms pass, cached by the hide
set, and features and trade routes become overlays. **The claim and its source
live together in `BLANK`, and each entry says which it is.** `features` is the
arbiter's own `none`. `trade_routes` is black because vanilla marks 995 tiles
out of 54,760 and DaC marks none at all. `roughness` is black because the layer
is a greyscale magnitude. `fog` is white because that is 87% of vanilla's layer
and 98% of DaC's - and **nothing in the four references says which way round the
engine reads that layer**, so the panel says "the colour most of the map is" and
claims nothing more. The four layers with a real vocabulary have no blank colour
and are not offered the checkbox: black ground is `wilderness`, black heights is
sea, and a black region pixel is a settlement marker.

**The legend is the region list too.** The cap is 48 colours for a magnitude and
the engine's own 200 for `map_regions.tga`, so DaC's 202 all list with province
name, tile count and share of the map. A colour no table knows is listed as
that, which puts DaC's stray `(1,1,1)` feature pixel on the screen rather than
only in 16f's future report.

**The probe names one tile on all ten layers** - localised name first, code name
in brackets - in **0.17 ms warm on vanilla and 0.80 ms on DaC**. One small
request on the CLICK: the hover readout stays where 16c put it, answered in the
browser off the region layer it already has, because that one runs per pointer
event. The two pictures say they have no value at a tile rather than being
sampled at coordinates that mean nothing in them.

**The region record is editable, and an edit is one line.** Legion, creator
faction, rebel type, resources, triumph value, base farming level, religions -
spliced into the line each field came from. Asserted rather than claimed: **all
198 of DaC's records and all 112 of vanilla's re-render byte-exact with no
edits**, and one field edited changes exactly one line of a 1,990-line file,
CRLF, tabs and the modder's own trailing comments intact. A missing `legion:` or
resource line is inserted where the format puts it, at the indent its neighbours
use. Three fields refuse a rename with the reason - in the form, in the text
pane and at the plan: the region's name and the settlement's are keys
`descr_strat.txt`, the win conditions, the campaign script and every `legion:`
line point at, and the colour is the map's own pixels, which is 16e's.

**The religion rule is enforced twice** - live in the form and again at the plan
- because it is the one that crashes the game on load. A set that does not total
100 says by how much and is refused before a byte is written. Warnings are kept
apart from refusals and carry their sources: Geomod's "leave it at 5" for the
triumph value, "4 is average, 6-7 highly fertile" for farming, and 16f's rule
about a resource that is neither hidden nor a trade resource, brought forward to
where somebody can fix it.

Also here: neighbours from the label image (27 ms on DaC, four-connected,
markers skipped, and the panel says land bridges and river crossings are 16f's),
Code View over `descr_regions.txt` with a span per field, Ctrl+Z over the
working copy, and a save that backs the file up, writes the Log entry that
undoes it, and **deletes `map.rwm`** - or the game loads the compiled map and
shows none of the edit.

**Two faults found by building it, both 16c's, both browser-side.**
`cmapRepanel` re-ran the canvas's wiring as well as the panel's, so every layer
ticked added another set of pointer listeners to the same canvas: measured at
eleven, where a 10-pixel drag moved the map 110 pixels. 16c ticked rarely enough
to hide it; 16d ticks on every legend opened and every colour hidden. And the
probe's row class `cmprow` was already the compare screen's, four hundred lines
further down the same stylesheet, so its four-column grid silently won - **a CSS
class name is as global as a top-level JS name in this page, and now gets
checked the same way.**

Measured in the browser after both fixes, on DaC: a pan frame is 0.010 to
0.023 ms from zoom 0.4x to 64x, a hover step 0.18 ms, the composite rebuild
0.015 ms, the hide-set mask 4.4 ms and a region outline 8.2 ms - the last two on
a click, once, cached.

## 16c - the renderer (2026-09-04)
`web/js/campmap.js` (834 lines), the view half of `campmap.py`, two routes in
`server.py`, and `tests/test_campview.py` at **50 checks, all passing** over
vanilla's map and DaC's. The first screen in V3.

**Python decodes, the browser draws.** `/api/map` is one manifest and
`/api/map/layer` is one layer as PNG. Every layer with a relationship to the
tile grid is served at **one pixel per tile**, sampled the way the engine
samples it, so the composite is one canvas and a picked pixel is a tile;
`water_surface` and `map_FE` have no such relationship and come back at their
own size, saying so, rather than being quietly stretched by the server. Layer
PNGs are cached on disk keyed by mtime, through the icons' never-torn route.

**The numbers, measured in the browser on DaC.** A pan frame is 0.02 to 0.18 ms
across zoom 0.4x to 64x, against 16.7 ms for 60 fps. A hover step - the cell the
cursor left and the cell it entered, and nothing else - is 0.046 ms. Building a
region's outline, the one per-pixel pass in the file, is 5.2 ms on a 74,000-tile
region and it runs on the click, once, cached. First read 588 ms cold, 1.1 ms
warm.

**The picked pixel is the pixel under the cursor**, and that is asserted rather
than claimed: 792 checks over eleven zooms, four origins and both edges of a
tile; the zoom-about-a-point invariant in all twenty cases tried; and, read back
off the canvas at 24x, the centre of a settlement tile is `(0,0,0)` to the byte
with the region's own colour on either side.

**Picking costs no round trip, and the test says why that is sound.** The
browser reads the colour under the cursor off its own copy of
`map_regions.tga` and looks it up in the manifest by packed key. That works only
if the served PNG and the Python index agree pixel for pixel, so every region on
every installed map is checked at its own anchor: 116 of 116 on vanilla, 200 of
200 on DaC.

**Vanilla's map is a second real map, and 16a never saw it** - it is under the
game root, not under `mods/`, so `_realmod.installed()` misses it. 295x189
against DaC's 510x487, 116 regions against 200. Both are now under test.

**The sea heuristic, measured.** One pass over the label image and the sea mask
- 6 ms on vanilla, 43 ms on DaC - counts each colour's sea tiles, and it is what
tells the ocean from a hole in the mod. Vanilla has four colours
`descr_regions.txt` never declares and **all four are 100% sea**; three are
one-channel misses of the ocean's own `(41,140,233)`, the same lossy-paint slips
16a found in the climates layer. DaC's ocean is 73,904 of 73,950 tiles sea, and
its undeclared 517-tile province has **not one** sea tile in it - 16a's
inference, now a measurement. 16f owns the rule; this is its count.

**Two faults the tests found.** A layer the wrong shape came out of
`_owner_of_port` as an `IndexError` and a 500, because the sea mask and the
label image are one byte per tile and index each other; `require_grid` refuses
by name now and the manifest degrades to the layer list, which is the only thing
that says which file to fix. And the map was read through `Registry.get`, which
warms the unit databases first, so a mod that ships only a map could not have
its map read at all - `describe` now, the same fix Home's readiness report got.

**A dropped layer request is retried before it is believed.** One of three
layers asked for at once came back `ERR_CONNECTION_REFUSED` and the same URL
answered 200 two milliseconds later. After three tries the server is asked for
its sentence, and that answer is read as JSON only when the status says it is an
error.

## V3 planned (2026-09-03)
The Campaign Map Editor is scoped and written into ROADMAP.md as **Phase 16,
sessions 16a-16k**, plus V3.1 to V3.3 as future releases. Four references were
read end to end: `Reference/Map/Demir.html` (the validation rule set and the
campaign database editor), Mylae's `src/components/map/` at
`refs/upstream/editor/main` (the paint tool), `Reference/Map/TWMapReader_source/`
(the reverse-engineered engine behaviour) and Geomod's manual plus the TWCenter
mapping tutorial (the format arbiter).

**The rewrite is Pillow, not C++, and that is measured, not assumed.** On DaC's
real map all ten TGA layers decode in under 100 ms, the unique-colour census is
6 ms for 202 colours, the region label image 5 ms and the per-region pixel
counts 9 ms. `descr_terrain.txt` caps a map at 510x510, so the biggest layer any
mod can have is about a megapixel. Demir's tool lags because it repeats the work
- a full-image `putImageData` per Bresenham pixel of a drag, ~5.7 M array
allocations per painted water pixel, an O(lines x objects) validator after every
edit, and the whole of `descr_strat.txt` re-parsed eight to ten times to save one
faction detail. Ported to C++ that is still wrong. The fix is a label image built
once, dirty rectangles, parse-once-splice-after, and nothing O(pixels) on the
interaction path.

**Two names are already wrong and 16a corrects them.**
`unittransfer/stratmap.py` is the `descr_model_strat.txt` cleaner, not the
campaign map, so the map modules are new files; and Mylae's `parseDescrRegions`
silently drops **every DaC region**, because DaC's records carry a `legion:`
line and his parser hard-codes RGB at line offset 4.

The format facts banked from the read - layer size rules, the sea-is-not-
greyscale test, the `(2t+1, 2t+1)` centre sampling, the TGA descriptor byte M2TW
crashes on, port ownership, region ID derivation, the 200-region cap - are all
in Phase 16's preamble in ROADMAP.md rather than repeated here.

## 16b - descr_strat.txt, read (2026-09-03)
`unittransfer/campstrat.py` and `tests/test_campstrat.py` at **75 checks, all
passing** over vanilla's two campaigns and DaC's. The file the whole campaign is
defined in, as a tree of line spans.

**Lines plus an index, never objects plus a serialiser.** Every node carries the
line it starts on, the line it ends on and the line each field came from;
`serialise()` joins the lines back. All three real files round-trip byte-exact,
DaC's included, and DaC's has no trailing newline, which a serialiser that
rebuilt the file would have quietly added. Demir's tool re-parses the whole file
after every edit, eight to ten times to save one faction detail, and it can
afford to only because it throws the formatting away.

**One pass, 144 ms, 6,100 nodes**, and every scoped count matches: 31 factions,
199 settlements, 1,044 buildings, 305 characters, 286 armies, 1,468 units, 161
character_records, 79 relatives, 812 standings, 57 relationships, 126 regions,
105 forts, 295 watchtowers, 1,131 resources. Every settlement and every
character resolves to a faction, 199 of 199 and 305 of 305.

**The interval index needs no sort at all.** A node is appended the moment its
first line is read, so the node list comes out of the parse already in document
order and a block plus its contents is contiguous in it. `node_at` is a bisect
plus a walk up the parents; `descendants_of` is a bisect plus a slice.

**Three pieces of format knowledge added.** `undiscovered` is a faction flag,
found in vanilla on the Aztecs. `character sub_faction <faction>, <name>, …` is
a real character form, and it is why reading that line positionally fails.
And brace depth must be counted on the line **with its comment stripped**:
Mylae's `factionBlockOps.js` has the depth rule, which is the right rule, but
counts braces on the raw line, so a commented-out brace shifts it. Depth is what
tells a settlement's own `region` field from the regions section at the bottom
of the file, and nothing else can.

**Nine lines in DaC do not parse and all nine are the mod's own.** A trailing
comma (3747), Sauron with no `age` (5376), `settlement tyuiop` (8464),
`named character, general` twice (9703, 10438), `rmour` for `armour` three times
(9983, 10947, 10948) and a truncated `weapon_lv` (10581). Vanilla has none. Each
is read as far as it can be, kept in the tree, and reported by line number,
because a parser that refused any of them would refuse DaC.

**One caveat.** Neither vanilla campaign contains a single `fort`, so the short
`fort <x> <y>` form is covered only by the synthetic half of the suite. DaC's
105 forts are all the long form.

## 16a - the map files, read (2026-09-03)
`unittransfer/maptga.py`, `mapvocab.py` and `campmap.py`, plus
`tests/test_campmap.py` at **62 checks, all passing** on DaC (61 in 16a; 16d
widened the probe's). The read half of
the map editor's engine: nothing paints, saves or validates yet, and everything
that will stands on the index built here.

**The header is ours, the pixels are Pillow's.** `maptga.py` parses the 18-byte
TGA header itself and hands only the pixel data to Pillow, because the header is
where the game is fussy: TWMapReader's author recorded that M2TW *crashed* on
descriptor `0x18` and `0x20` and that `0x08` is what works. DaC's ten layers are
nine RLE and one uncompressed, two descriptors, one with an ID field, and every
one with a v2.0 footer. All ten now **re-encode byte for byte identically**,
RLE included, which was not a design goal so much as the proof that nothing is
being quietly reshaped. `water_surface.tga` also carries a 495-byte extension
area addressed by an *absolute file offset* in the footer, so a layer that
re-encodes to a different length has that offset moved; without that the file is
broken in a way nothing would notice until the game read it.

**`descr_regions.txt` is positional, and the anchor is the RGB line.** Mylae's
parser hard-codes the RGB at line offset 4, so its resync guard silently drops
**every DaC region** - DaC writes the ten-line `legion:` form. Here the `R G B`
line is found by shape, the three lines before it are settlement, creator and
rebel type, and what follows is resources, triumph value, base farming level and
religions. 198 records read, 197 of them in the legion form, the file
re-serialises byte-exact with its CRLF and tabs, and every field carries the
index of the line it came from so an edit in 16d is a one-line splice.
`edbvocab.regions()` now delegates here rather than keeping a second parser: its
own copy found the resource line by looking for the first comma, which is right
until a region carries a single resource.

**The index, and the two rules nobody else implements.** Region IDs are the
order a colour is first met scanning row-major, skipping settlement and port
pixels *and* skipping tiles that `map_regions` calls land while `map_heights`
calls sea; ports belong to the land opposite their dock, by the cardinal rule
Gigantus established. On DaC: 202 unique colours, 199 settlement pixels, 77 port
pixels, ids contiguous 0-199 and identical across two independent reads, every
port resolving to an owner. About 450 ms for the whole read, once, at load,
and nothing O(pixels) anywhere near an interaction.

**Two of the scoping numbers were wrong and measuring corrected them.**
`Image.quantize` with a fixed palette builds the label image in 3 ms and is
approximate - it put 1,320 of DaC's 248,370 pixels on the wrong region even with
every colour of the image in the palette exactly - so the label image is an
exact dictionary pass at 61 ms instead. And the sea rule's evidence was
misstated: 165 of DaC's 420 height colours are non-greyscale, of which only 19
are `(0,0,B)` blues. At tile centres, where the rule is actually applied, it
agrees with ground types on 99.9% of tiles.

**Four defects found in DaC, all now 16f's test cases.** The stray `(1,1,1)`
pixel in `map_features.tga`; five colours in `map_climates.tga` that no climate
declares (10 pixels, each a one-channel miss of a real climate); a 517-pixel
region painted `(100,160,100)`, one channel off `Dunland_Province`'s
`100 150 100`, that `descr_regions.txt` never declares; and the settlement pixel
standing inside it at image (339,65). The index reports each of them rather than
rounding it to the nearest sensible answer.

**One inference is ours and says so in the source.** DaC's port at image
(75,107) has a settlement pixel on its land side, so the dock rule returns black.
It is resolved through the marker to that settlement's region; no source states
this, but 77 of 77 ports find an owner with it and 76 without.

## v2.1.11
**A subrelease, same standing as 2.1.2 through 2.1.10.** One ask with a long
reach, one piece of wording, and a sweep.

**Every panel resizes** (`web/js/core.js`, the `rsz*` block beside
`splitInstall`; `::-webkit-resizer` and `.drawergrip` in index.html). Every
scroll box on the page gets `resize:vertical`, the dialog gets `resize:both`,
and the drawer gets a hand-rolled left-edge bar because its right edge is
pinned and the browser's own corner would drag it off the screen. Sizes live
in `pane_sizes` on `/api/settings`, keyed by a box's `id` or its classes and a
dialog's class, clamped to the window on the way back in.

**The boxes find themselves.** A scroll box in this stylesheet is a rule that
sets `max-height` and `overflow:auto` together and there is no second kind, so
`rszSelectors` reads `document.styleSheets` once at startup and collects the
31 selectors that do - which means a list written next month is resizable the
day it is written. `.wpop` is skipped (a menu that closes on the next click
must not carry a remembered height) and `.modal` is skipped because
`rszModal` sizes it in both directions instead.

**Two things the browser gets wrong on its own, and the whole of the code is
undoing them.** A `max-height` outranks the `height` a drag writes, so the
ceiling is cleared on `mousedown` in the corner, in the capture phase, which
is the last moment before the browser starts its own drag - without that the
first drag on any box did nothing and only the second appeared to work. And
these screens rebuild wholesale (a keystroke in the pool filter replaces every
row), so a `MutationObserver` on `document.body` puts the size back on the
element that replaced the one that was dragged. That observer coalesces on a
**`setTimeout`, not `requestAnimationFrame`**: a window the OS considers
occluded is given no frames at all, and a dialog opened behind another window
came up with none of its boxes wired. Nothing is touched until it is dragged,
so an untouched screen lays out exactly as before.

**"<name>.txt is newer"** (`web/js/strings.js`) was a comparison of two file
dates presented as a warning, with no statement of what was wrong. It now
reads "…is newer than this .bin" and carries a `qm()` card: the game reads the
`.bin`, the `.txt` was saved after it was built, so what the `.txt` has been
made to say since is not on screen in the game - which is usually how the mod
was written and not a fault at all.

**No em dashes.** 4176 of them across 171 tracked files, swept to plain
hyphens in one pass - every occurrence was ` - `, a dash left at the end of a
wrapped line, or a lone dash standing for "nothing here", and a hyphen is
right for all three. `dev/checks/prose_check.py` grew `ANY_EM`, which scans whole
files rather than UI strings, so one that comes back is a reported hit.

**Also in the build:** battle-model-entries-only transfers (`models_only`,
`GET /api/unit_models`, `transfer.unit_model_index`), a swatch-plus-hex colour
picker on the faction editor that no longer closes the OS picker on every
drag, a player-visible name for a newly cloned unit, and the OS folder dialog
raised to the front from a watcher thread instead of opening behind the
browser.

## v2.1.10
**A subrelease, same standing as 2.1.2 through 2.1.9.** Three asks: the model
beside a transfer, the building's art beside a recruit pool, and that pool's
row laid out as two halves instead of four columns.

**The 3D column, over the composer** (`web/js/transfer.js`, `cmpPrev*`; the
`#cmpSplit` wrapper in `renderComposer`). The third host for `v3Mount` after the
unit editor's and BMDB's, and a copy of the editor's shape rather than a
refactor of it: the three differ in what they list, which mod they draw it from
and which setting turns them off, and the shared part is already `v3Mount`
itself. The three careful things are the editor column's three - the canvas is
DETACHED across a re-render rather than rebuilt (`renderComposer` runs on every
tick box, so rebuilding would refetch a 30 MB mesh per click), there is only
ever one viewer on the page, and folding pauses the draw loop without giving up
the mesh.

**What it lists is BOTH MODS.** A transfer is the one screen where the models on
the page belong to two different mods: the source unit's entries, and - once a
base or replaced unit is picked - that unit's own out of the destination, each
`<optgroup>` labelled with where it came from and `v3Mount` handed the mod per
entry, not per screen. "Is this the unit I meant to overwrite" is what the
replace mode exists to get wrong. The entry list is derived from the UNIT LIST's
fields (`models`, `soldier_model`, `armour_ug_models`, `officers`) rather than
the editor's payload - the composer never loads a unit detail - and it applies
the editor's own rule about `armour_ug_models` on top, plus one the editor does
not: the men before their officers, since `model_names()` reads the soldier line
first and a unit whose soldier line was dropped would otherwise open on its
standard bearer.

The composer goes `modal wide` whenever the column is on (a model squeezed
beside a 640px dialog is not a model), the choice rides on
`state.settings.transfer_preview`, and the column is given up - context, loop
and node - by `closeModal`, by `doApply` before the progress card takes the
modal, and by `openComposer` before it rewrites the modal for the next unit.
`v3Open`'s markup stash detaches it for the same reason it detaches the
editor's.

**Building art on the Recruitment tab**, and the culture question it opens.
A tier's picture is `/building_icon`, which is keyed by CULTURE - and this tab
is not showing a culture: its rows come from every building line in the mod. So
the row's own `requires` answers it, through `ov.faction_cultures`: a pool gated
to `factions { aztecs, }` wears what those factions build. Measured on DaC,
that alone was not enough - a mod-invented level like `ancestral_dun` is drawn
for exactly ONE culture, and every other row would have been a placeholder.

`buildings.find_icon` gained `any_culture`, off by default: after the picked
culture's own art and its vanilla fallback, it sweeps the mod's other culture
folders. It stays OFF for the building browser, which is showing one culture on
purpose - a level that culture has no art for is a fact about that culture, and
the grid says so - and the Recruitment tab and its ＋ picker pass `&any=1`.
Verified against DaC: all six of a Dunlending unit's tiers answer `mod` where
`greek` (the browser's last culture) answered `placeholder` for every one.

**The pool row is two halves, not four columns.** WHAT it sits on - the art, the
line's name, the tier - is the left of the top line, touching, because "a
barracks" and "which barracks" are one answer; the numbers hold the right,
pushed there by a new `.ernums` wrapper and still at a fixed width. WHO may use
it is the second line, right-aligned to end where the numbers and the row's
buttons do, growing back leftwards across the full width when a clause needs it.
`.erb` stopped being `flex:1 1 150px` - a growing name column is what put the
tier at the far end of the row's slack. The header's own `.eract` now reserves a
button's width, which is what it takes for "the header labels sit over the boxes
they name" to be true; they had been 33px to the right of them since the tab was
written.

`tests/test_buildings.py` grew section 11 - four checks on the sweep against a
planted two-culture art tree: off, a culture with no art for the level is a
placeholder; on, the one culture that draws it supplies the art; the culture's
own art still wins when it has any; and a level nobody draws is still a
placeholder. `test_buildings_http` checks `&any=1` is accepted. Suite: 72 of 72
modules, all green.

## v2.1.9
**A subrelease, same standing as 2.1.2 through 2.1.8.** One ask and the tail of
the session before it: recruitment reachable from the unit, and the UV layout
beside the model.

**Recruitment is a tab on the unit** (`web/js/edrecruit.js`, new; the
`?building=&lvl=&unit=` route in `core.js`; `.erpool` and the ＋ picker's styles
in `web/index.html`). Everything a unit IS was on four tabs; where it can be
HIRED was in another module, reached by leaving the unit, finding one of the
four or five building lines that train it, and reading its numbers off a row
among sixty. The building browser already had the panel that puts those rows
side by side (`bldShowUnit`) - this is that view from the unit's side, and
editing: all four pool numbers, the `requires` clause, a 🗑 that takes the pool
off the building, and a ＋ that puts the unit on a new one.

**No Python.** A `recruit_pool` line already had a reader
(`buildings.unit_instances`) and a writer (`buildings.plan_edit`), and this is a
second FRONT for them rather than a second implementation - the same capability
ops, the same clause dialog, the same plan → apply road - so a pool edited from
the unit and one edited from the building cannot drift apart. The one shape that
had never been sent before is the request: this tab reaches into several
building lines at once and belongs to none of them, so **every** edit rides in
`also` and the main body carries a line name with an empty `levels`. That is
also the right way round for the recruitment-limit check, which merges the
file's existing pools for an `also` line and would otherwise count a payload of
three rows as the whole level. Measured against both installed mods, one Save
over three building lines wrote exactly its three edits, moved nothing else, and
one Undo restored the EDB byte for byte.

**The clause dialog is borrowed, not copied** (`kind:'edrec'` in
`bldClauseApply` / `bldClauseCancel`). It could not take the usual route: it
stashes the modal as MARKUP, and the unit editor holds a live WebGL column
inside that modal, so putting the string back would install a dead copy of the
canvas and orphan the real one. The two `edrec` branches re-render the editor
from state instead, which hands the column over the way a tab switch does. Same
reason the ＋ picker keeps no stash. `loadBuildings` also stopped writing
"Reading …'s buildings…" into `main` when a dialog is open over it - this tab
asks for the overview from behind one, and the message was what you found on
screen the moment you closed the editor.

**A building is one click away, in its own tab.** `?building=&lvl=&unit=` opens
the Buildings module on that line, at the tier the pool sits on, and flashes the
unit's rows (`bldJumpPool`) - a barracks trains sixty units and scrolling for
the one you came for is the step the link exists to skip. And because a
recruitment save moves EDB line numbers, a building left open behind the editor
has its working copy dropped rather than carried back into it: its capability
rows are numbered against the file as it was, and `backToBuilding`'s comment
that "a unit edit never touches the EDB" stopped being true the moment this tab
could write one.

`tests/test_unit_recruitment.py`, 42/42 across DaC and Reforged: the row payload
carries every field the tab keys on, `cap_line` is unique, an `also`-only request
plans, a rewrite moves no line and leaves the 173 capability lines it never
mentions byte-identical, and rewrite + delete + append across three lines come
back as three changes with the other two lines named.

**The UV layout, beside the model** (`web/js/viewer3d.js`, `.v3uvpane` in
`web/index.html`). `Show UVs` paints the coordinate onto the MODEL; this is the
other half of the same question - the SHEET, with the mesh's islands drawn over
the art they sit on, which is what a UV editor shows and what a retexture is
actually done against. A 2D canvas, not a second WebGL context: the drawing is
one image and a few thousand lines, and a second context is a second copy of the
mesh on the GPU for a picture the CPU draws in a millisecond.

**It is drawn in the BOUND IMAGE's own space**, not in the mesh's u: one square
per sheet, at the aspect the art really is, with the UVs put through the same
scaling the sampler puts them through to land on it. A pair is two squares side
by side; a mount's lone sheet is ONE square, and the two units of u its mesh is
written in are half a square each. Framing on the mesh's u instead drew a 1024
square sheet across two tiles - a picture of the coordinate rather than a
picture of the art, and stretched art is exactly what this view exists to catch.
**v goes down**, because M2TW is Direct3D and the texture is bound unflipped, so
the sheet is drawn from its top-left at (0,0) and an island sits over the art it
names rather than its mirror. Nothing is folded into 0..1: an island running
past the sheet is drawn where it lands, on a repeat dimmed to 30% so that
leaving the sheet reads as leaving it.

One colour per part, on the island and on that part's row in the list, so the
two can be read off each other; only the groups the viewer is DRAWING are drawn,
so a variant swap or a hidden slot changes the map with it (three heads laid
over one sheet is not a UV map). Click picks by testing every drawn triangle -
exact, where a nearest-island guess is wrong on overlapping shells - and names
the part, its u/v box, and whether it leaves the sheet it was authored in; the
cursor readout gives u, v, which sheet, and the pixel. Side by side with the
model when there is room for two; docked, or under 1100px, the layout takes the
stage and the button is the way back. `v3Draw` now returns on a zero-size canvas
rather than sizing to a made-up 640, which is what that takeover leaves behind.

Verified in-browser against DaC: `lossarnach_ug0` (a real pair - picking
returned `hair`, `head`, `eyes`, `clap` from their own centroids, zoom held its
anchor to 4e-4 of u, and the caption read `head u 1.33–1.55 · v 0.73–0.87`), and
`mount_naru_horse` (one texture, and the case below).

**Every mount in every mod was drawn with its texture tiled twice** (`v3Apply`,
`v3TexCase`). Chasing the UV layout's framing of a horse turned up a bug in the
RENDERER, not the drawing: the layout was faithfully showing a space the shader
had wrong. There are **three** shapes an entry's texture set comes in and the
viewer knew two:

  * a real pair, glued here - u halved, as always;
  * an entry that **names** an attachment and it is the main file again (which
    mods write constantly - it is what the Blender addon exports for an empty
    slot) or one the mod does not ship. The game glues two sheets, so the art
    repeats every unit and binding the one sheet at FULL u reproduces
    main-glued-to-main exactly. This is the case the old comment described, and
    it stays;
  * an entry naming **no** attachment texture at all - every ordinary mount.
    There is nothing to glue and no far half to reach, so its one sheet spans
    the whole two-unit space and u must be halved TOO. It was not, and that
    tiles the sheet twice across the model.

The two were collapsed into "one sheet or two", and the empty slot took the
wrong branch. With `uUScale` telling the truth again, `Show UVs` needed no new
period after all - its dimming and its red line go back to keying off that one
uniform, and the only thing it gained is `uPair`, because "how far was u scaled"
and "are there two sheets to tell apart" had quietly become different questions. **Measured, not reasoned**: map each triangle's texel-space edges
onto its own 3D plane and the singular values of that Jacobian say how far from
square its texels are. Whole models, median -

| entry | attachment slot | full u | half u |
|---|---|---|---|
| `lossarnach_ug0`, `ox_mount`, `crag_warg_riders` | real pair | **1.21–1.24** | 2.02–2.04 |
| `mount_naru_horse` | empty | 2.00 | **1.08** |
| `anorien_barded_horse` | empty | 2.02 | **1.18** |
| `mount_eastern_armoured_horse_grey` | empty | 2.22 | **1.47** |

The pairs are the control and they answer the way they must; the mounts invert,
and the 2.0 is the factor of two standing up to be counted. Confirmed against the
art as well: `mount_naru_horse`'s groups, halved, land exactly on it - Body
0.005–0.662 on flanks painted across x 0–0.66, `armor` 0.017–0.463 on barding at
x 0–0.47 (and its v 0.271–0.567 matches that band untouched, which is what pins
the axis that was never wrong). On screen the barding stops being striped and
becomes plates, and the layout's islands sit on the art they name.

So `uUScale` is 0.5 whenever what is bound SPANS the two units and 1.0 only for
the glue-it-to-itself case, and the parts list stops labelling half of a lone
sheet an "attach sheet" when the entry carries no such texture - it says "right
half" instead. Those labels are repainted from `v3Apply` as well as from the
render, because a skin arrives after the panel is drawn and the panel would
otherwise be describing a pair as a lone sheet. v2.1.8's "a lone sheet's pair
boundary is every integer u" was true only of the case that names one.

**The unit editor's preview picker drops the `soldier` line's model when the
unit has `armour_ug_models`** (`edPrevEntries`). The engine draws the upgrade
list, one model per armour level, and never that entry: Uruk-hai Bodyguards
names `heavy_uruk_sword` on its soldier line and puts `isengard_bodyguard` in
both upgrade slots, so the picker was offering a model the unit is never seen
in. The test is per MODEL, not per unit - Uruk Bodyguard's
`mordor_uruk_bodyguards` is the soldier line AND upgrade 1, and an entry earns
its place by any slot that is not the soldier line. A unit with no upgrade list
is the other way round and keeps it, and the list can never come back empty.

**The docked viewer's canvas is resizable** (`v3GripDown`, `.v3grip`). The column
already had a draggable left edge; inside it the canvas sat at the stylesheet's
240px floor and took whatever a twenty-one-row parts list left, which on a tall
model is a letterbox. The bar under the canvas drags that boundary and the height
persists (`v3_dock_px`), double-click restores the default. It sizes the STAGE,
not the controls: the docked column is as tall as its contents, so giving the
controls a height grows the panel and leaves the model exactly where it was -
measured, after the obvious way round moved nothing.

## v2.1.8
**A subrelease, same standing as 2.1.2 through 2.1.7.** Two asks in one session,
both extending a module that already existed, and neither of them a bug.

**A faction can be added, by cloning one that works** (`unittransfer/factionclone.py`,
new; `/api/factions/clone_plan|clone_apply`; the **＋ Add a faction** dialog in
`web/js/factions.js`). Phase 11 shipped the Factions editor with a written
refusal - a slot lives in nine files, so one that exists only in
`descr_sm_factions.txt` is a mod that will not load, therefore no create. Right
about the problem, wrong about the conclusion: the answer is to write them all.
**Twelve, as it turned out.** Grepping the installed mods for a slot found
`export_descr_buildings` (the `requires factions { … }` clauses that let a
faction build and recruit at all), `descr_sounds_accents` and
`descr_faction_standing` on top of the nine that docstring listed - a plausible
number nobody had measured, which is the kind this project does not keep. Every
surface that said nine now says twelve.

TWCenter's own step-by-step (`Reference/TWCenter/Creating a world - adding a new
faction/`) is the spec, and its method is why this is safe: **it never invents a
value.** Every step is "find where the donor is named and name the clone too,
with the same value", so there is no question of what colour or roster the new
faction gets. Nine cloners rather than one search-and-replace, because the
donor's name is doing something different in each file - a record to re-head, a
section to copy, a braced block, a shared comma list to join, length-prefixed
texture records. Art is **found, not listed**: anything under `ui`, `menu` or
`banners` carrying the slot as a token. One transfer id covers the lot, so undo
puts the whole faction back out of existence in one go.

**Three files name the donor as a judgement** - a trait named after it, an
ancillary's `FactionType` operand, a prebattle speech - and are counted and
reported, never appended to. `descr_strat` is reported and not written for the
same class of reason: two factions cannot start in the same settlement, so there
is no donor answer that would still be right. **Deleting stays refused**, and
now for a sharper reason than phase 11's: a clone copies the donor's answer, a
delete would have to invent one.

Four bugs the tests caught, each worth remembering: the game files are **CRLF**
and `$` sits after the `
` (three cloners matched nothing, two ate the `
`);
`_` is a word character in a data file and a **separator** in a text key (one
boundary found `{SICILY}` and none of the sixty `EMT_` keys); `add_texture_factions`
reads **one entry's** raw text, not the file (handed the whole modeldb it finds
no groups - a clone with no skins); and a file may spell the same list two ways
(`descr_faction_standing` writes both `factions { … }` and `exclude_factions
{ … }`, and DaC has 164 of the first and **none** of the second, so matching only
the second would have cloned nothing at all in one of the two installed mods).
`tests/test_factionclone.py` 64/64 against the real mods, read-only;
`tests/test_factionclone_apply.py` 30/30 writes a synthetic mod and undoes it
byte-exact. That second suite exists because `transfer.undo` deletes a created
path with `unlink()`, which raises on a directory and is swallowed - so copied
art is listed in the manifest one file at a time, never as a folder.

**Show UVs in the 3D viewer** (`web/js/viewer3d.js`). Paints the UV coordinate
instead of the art in the same space the sampler uses, so the tiling the shader
comment has always described is visible: blue main sheet, amber attachment
sheet, dark for the repeats, red where the pair restarts. 32 checker cells to a
sheet is **measured, not picked** - real parts span 0.07 to 0.33 of u each, so a
coarser grid gives a head less than one whole cell and says nothing about it.
Verified in-browser on a real pair (body main, bow and quiver attachment) and on
a lone-sheet mount, which correctly shows no amber and drops that row from the
legend.

## Previously (v2.1.7)
**A subrelease, same standing as 2.1.2 through 2.1.6.** Both halves are the
modeldb reader being wrong about a file that was not, and they arrived together
from two mods on one evening.

**An attachment texture's sprite slot can hold a name** (`modeldb.get_attach_sprite`).
It is a bare `0` on very nearly every entry of every mod, and the reader had that
written down as the only value the field could take - a number there was "not a
length, because there is no name for it to be the length of". Thera_Redux and
BOTET each put a real `unit_sprites/....spr` in one. Read as names, both files run
to a clean EOF and round-trip byte-exact, which a desynced read does not do across
another eight hundred entries; the TWCenter syntax checker in `Reference/` walks
attachment groups with the same routine it walks body groups, for the same reason.
Worth noting where the old rule was NOT enforced: every span walker in this file
already read that slot with plain `get_string`, so the entry reader was the odd one
out and this puts it back in line with them rather than away.

The `01` case the guard was written for is real and still refused. The two are told
apart by looking rather than by rule: a sprite is a `.spr` path that fills exactly
the characters its length claims and stops on whitespace, and a stray digit's
"name" is none of those three. `tests/test_modeldb_attach_sprite.py` carries both
mods' real sprites as fixtures, plus `5 horse` - a self-consistent name that is not
a sprite - so the discriminator is pinned as "it is a sprite path", not "the
arithmetic works out".

**Evidence outranks inference in the desync message** (`modeldb._desync_message`).
A wrong count and a wrong length land the reader in the same place, and the message
led with the count in both cases: `e.note or _suspect(...)`. `_suspect` reports a
length the reader WATCHED overrun its own name; the note is worked out from where
the read stopped. So the sighting goes first now. BOTET's `mount_elephant_rocket`
is why: its count of 2 is honest and a normal map's length is written 64 for a
61-character name, and the old sentence sent its owner to delete a texture group.
`_suspect` also measures the rest of the line when a name ran off the end of one,
which is the number to type - hedged deliberately, because paths in this file
contain spaces (`Final European Light_hre_diff`) and that measurement is where the
name probably ends, not where it certainly does.

A third thing fell out of pointing the suite at a real file:
`tests/test_modeldb_header.py` asserted `entries + 1 == header count`
unconditionally, and a modeldb with no leading `blank` sentinel counts every entry
as real. Thera_Redux is one, so the check failed on the mod rather than on the
tool. It now uses the same rule `ModelDb.to_text` writes back with.

## Earlier still (v2.1.6)
**A subrelease, same standing as 2.1.2 through 2.1.5.** Three things, and the
first two are one thread.

**The M2EX mark did not survive being read back.** `modflags` stores it per mod
folder and accepted either a Mod or a bare path; the bare-path branch was
`getattr(mod, "root", mod)`, and a `Path` HAS a `.root` - its anchor, `\` on
Windows. So every path-shaped read keyed to the drive root of the working
directory: one shared row for every mod on the machine. `/api/mods` is exactly
that read, which is why ticking the box looked right (answered from a Mod) and
the next fetch of the mod list showed it clear. `modflags._root_of` now only
treats `.root` as a mod root when the thing is not a path. The regression test is
in `tests/test_modflags.py`, and it is the two-readers-agree shape: off a Mod,
off a Path, off a string, and no row keyed to a drive root.

**Projectile effects now travel to an M2EX destination** (`unittransfer/effects.py`,
`transfer._plan_effects`). Effects were never ported, for a good reason: they live
in four files shared by every projectile in the mod, and how many the engine loads
is another hardcoded table - what is past the end is dropped silently. M2EX
replaces that table, so for a destination marked for it the set block, the effects
it lists and the `.CAS`/texture files those name are copied, each block back into
the file of the same name it came from (which file a set lives in is what it MEANS
to the engine). A set the SOURCE does not declare is still placeholdered - it is
vanilla's and not ours to move.

Two things about real effect files that the old scanner got wrong, and that any
future reader of them must not: `effect_set < 3 4 > name` declares one body of a
set per graphics-detail band and the NAME follows the brackets (the old regex
recorded seven sets per stock mod as `<` and dropped the real names, so a
projectile pointing at a set the destination DID define was blanked anyway); and
DaC's impacts file leaves a brace open, so a block ends at the next header or at
depth zero, whichever comes first.

**A unit added to a building's recruitment lands at the top** (`bldAddPoolRow`).
Display order only: the server appends every new capability above the block's
closing brace whatever order the list is in, and edits existing lines in place by
the EDB line they came from, so the file is byte-identical to what the old push
produced. A batch keeps its pick order.

## Before that (v2.1.5)
**v2.1.5 IS A SUBRELEASE, same standing as 14j, 2.1.2, 2.1.3 and 2.1.4 - real
features, not folded into Phase 16 because Phase 16 (the Campaign Map Editor) is
a different program.** All of it is the modeldb cleanup deciding what is dead,
and being wrong about it. It came out of a mod that stopped launching after a
clean-up; chasing that turned up three separate places where a model the game
genuinely needs was invisible to the scan.

**`change_battle_model` is read** (`bmdb.script_models` /
`_BATTLE_MODEL_KEYWORD_RE`). The script command that swaps a character's model
mid-campaign broke both existing patterns at once: the bare-word one never fired
because the character before `battle_model` is `_` rather than a space or comma,
and loosening it to fire would have captured `turks` - the faction, because this
form puts the model on the END. So the keyword is matched with whatever prefix it
carries and the prefix decides where the model sits; taking the LAST argument
rather than the third also keeps a two-argument variant working and reads an
unknown future `*_battle_model` command as a command instead of ignoring it. An
entry named only this way is invisible to every other net here - no unit fields
it, no mount or `descr_character.txt` names it - so it reads as textbook dead
weight. 17 occurrences on Divide and Conquer, naming three models, one of which
exists nowhere else in the mod.

**Campaign files are found where mods actually put them** (`bmdb.campaign_files`,
`luascan.mod_files`). The old walk listed the immediate children of
`data/world/maps/campaign/`, which misses a custom campaign (`campaign/custom/<name>/`,
one folder deeper), a custom battle (`world/maps/battle/custom/<name>/descr_battle.txt`,
a file kind never opened at all), and an installer's alternate trees (`Activate/`,
`extra/`) - copies now, the live mod the second somebody runs the mod's own
switcher. The whole mod root is walked instead: 2 campaign files became 15. Each
is labelled by its path inside the mod, because the parent folder stopped
identifying a file once those two filenames turned up in six trees.

**One tree walk, not four** (`Mod.scanned_files`). `lua_files` already walked a
hundred thousand files and kept only the `.lua`; it now keeps the campaign
scripts and the text files too, and three callers take three slices of one cached
answer.

**🧹 Clean up BMDB → Recheck past cleanups** (`bmdb.recheck` /
`revert_recheck`, `GET /api/bmdb/recheck`, `POST /api/bmdb/recheck_revert`).
Every other net answers "may this go?" before anything moves; this answers the
question that only comes up afterwards, with the game already refusing to launch.
It cannot be part of the audit and that IS the point: the audit describes the mod
as it is, and a file that is gone is not in the mod to be described - the only
surviving record it ever existed is the cleanup's own log entry. So it reads the
log, re-derives what each run removed, re-tests all of it against today's nets,
and says whether a copy survives to put back. Reverts go through the same
backup-and-log machinery as every other write here, so a wrong revert is itself
undoable. A run whose backup AND export folder are both gone is still reported -
the log remembers - but marked unrecoverable, with no button that would fail.
A cleanup now also **writes down which entries it removed**, so that stays
answerable after the backups are gone; older runs are recovered from the export
folder's `removed_battle_models.modeldb`, or by diffing the backed-up modeldb.

**The mod's other `battle_models.modeldb` files stay ignored, on purpose.**
`battle_models.modeldb.bak`, `battle_models_og.modeldb`, a working copy under
`from_modeldb/` - they look like a second opinion about which meshes are alive
and are not one: each is a snapshot of an OLDER state of the same file, so
honouring them would hold alive every file the mod has ever used and no cleanup
could free anything again. Never read, never token-scanned as text either (a
modeldb names thousands of files, so reading one as text makes every file in the
mod "mentioned somewhere"). New is that the reasoning is written at the skip, the
Recheck dialog states it on screen, and a test pins it.

**The text scan streams** (`bmdb.unit_model_refs`). Holding a whole file plus a
lower-cased copy of it is a `MemoryError` on a mod carrying
`data/sounds/Music.dat` - two gigabytes - and the server returned a 500 with the
scan half done. `.dat` was the mistake and is out of `TEXT_SUFFIXES` (in M2TW
that suffix is the engine's binary containers), but the fix is the scan: a line
at a time, so no file can double itself whatever its suffix claims, with a
NUL-byte sniff skipping anything else binary. Line numbers fall out for free.
292s → 22s; the whole recheck 356s → 26s.

Also **`app.py --no-browser`**: serve without throwing a tab at the system
default browser, for anything driving the UI itself. The "no browser loaded the
page" warning is suppressed under it, because there that is the expected outcome.

**The release zip has the vanilla building art in it again.** v2.1.1 to v2.1.4
all shipped WITHOUT `vanilla_ui/` - ~19 MB instead of ~54 MB - so Buildings mode
showed a placeholder for every icon a mod doesn't ship its own copy of, which is
most of them. The cause was that bundling it was an opt-in flag
(`--with-vanilla-ui`) and it was forgotten four releases running. It now ships by
default (`BUNDLED_DIRS` in `dev/release/build_release.py`), a missing `vanilla_ui/` stops the
build with a `SystemExit` instead of logging a shrug, and `assert_bundled()`
reads the FINISHED ZIP back and refuses to hand over one without the art -
because every earlier step can be right and the artefact still wrong.
`--no-vanilla-ui` remains for a deliberately slim build; nothing routine passes
it. **A portable release zip is ~50–55 MB; ~19 MB means the UI is missing.**
The rule is written down in `HANDOFF.md` under STRICT RULES, along with "release
means do the release, all of it, including the upload".

Notes: `docs/releases/RELEASE_2_1_5.md`. `tests/test_bmdb.py` 104 → 143 checks.
Suite: 68 of 68 modules.

**The one rule that carries the risk in this release:** the recheck is only as
good as the nets behind it, so a clean verdict must never read as more than it
is - it means nothing a past cleanup removed is named by anything THIS BUILD
reads. The dialog lists exactly what it read and how much of it, so the verdict
can be checked rather than believed.

**v2.1.4 IS A SUBRELEASE, same standing as 14j, 2.1.2 and 2.1.3 - real features,
not folded into Phase 16 because Phase 16 (the Campaign Map Editor) is a
different program.** All of it is the tool getting out of the way.

**The browser's Back button steps back through the toolkit's own screens** rather
than out of the page (`web/js/core.js`, `NAV_LAYERS` / `uiBack`). No recorded
history is replayed: every layer already knows how to close itself, so a press
asks the layers innermost-first "are you what is on top?" and the first that says
yes goes back exactly as its own on-screen button would - a press and a click can
never become two different ways out of one screen. One spare history entry sits
ahead of the page and each press spends it; a press that closed something puts it
back. At Home with nothing open the spare is left spent, so a second press leaves
the page: the tool does not trap you in itself.

**The four numbers in "City and castle, side by side" are editable on both
sides**, with **Copy city → castle** under each half. This half's row is already
in the working copy; the twin's is staged in `work.also` against the EDB line it
already occupies - an in-place rewrite, not a second copy of the unit - which is
why `variant_compare` now sends `cap_line` and `faction` per side (`_pool_side`
in `unittransfer/buildings.py`). A row that comes into step as you type is not
pulled out from under the caret.

**Unit cards on disk / Info cards on disk** show each picture at the size the
slot above shows it, and that slot drops its own picture as soon as there IS a
list - it was only whichever faction folder resolved first, i.e. a copy of the
first row below. It keeps what only it has: the import that fans one picture into
every faction folder that owns the unit. **The 3D viewer opens closer**: a unit's
height fills the frame (92% on Gondor Spearmen, up from 48%) instead of a
horizontal spear deciding how far away the man stands. And **Preview is called
Probe** everywhere the word is on screen - the word only: function names, CSS
classes, `/preview_image` and the `model_preview` setting are untouched, and the
3D viewer's own "3D preview" keeps its name, because it is a picture, not a plan.

**A modeldb whose read died on an innocent line now names the character that did
it.** An attachment texture group's fourth field is the sprite slot, and an
attachment has no sprite, so it is always the bare `0` that means "no name
follows". A digit left glued to it by a hand edit (`... .texture 01`) made the
reader eat the next field and die two lines lower on a word that was fine -
reported from the wild on Tsardoms MP, entry #333, and now refused AT the
character with the fix in the sentence (`_Reader.get_attach_sprite`). It refuses
rather than assuming the 0: the span walkers in `modeldb.py` re-walk the same
bytes to place an edit, and one of them reading a file differently from the
others is how a save writes at the wrong offset.

Notes: `docs/releases/RELEASE_2_1_4.md`. New: `tests/test_back_button.py` (21),
`tests/test_variant_edits.py` (46), `tests/test_modeldb_attach_sprite.py` (23).
Suite: 68 of 68 modules.

**The one rule that carries the risk in this release:** an edit typed on the
twin's side is staged by the **EDB line that row already occupies**, so a row the
panel mirrored a moment ago - which has no line in the file yet - must not
inherit the *other* building's line number. `bldVarTake` clears `cap_line` on the
copy for exactly that reason, and `tests/test_variant_edits.py` pins it.

**v2.1.3 IS A SUBRELEASE, same standing as 14j and 2.1.2 - real features, not
folded into Phase 16 because Phase 16 (the Campaign Map Editor) is a different
program.** It is about disk, and about gaps nothing else can see. BMDB mode goes
from two tabs to four: **Strat map** (`unittransfer/stratmap.py`,
`web/js/stratmap.js`) audits and cleans `descr_model_strat.txt` +
`data/models_strat`, and **Unit cards** (`unittransfer/cards.py`,
`web/js/cards.js`) hashes every unit and info card, removes the art of
dictionaries no unit claims and folds the identical copies into the merc folder
the engine already falls back to. Together, **700 MB** off Divide and Conquer.
Beside 🧹 Clean up BMDB there are now **🛡 Fix ownership** and **🌐 All factions**
(`bmdb.ownership_audit` / `ownership_edits`), which give a model entry a texture
record for every faction that fields a unit drawn with it - or for every faction
in the mod. The **3D viewer's divider is draggable** on both docks
(`core.js` `splitInstall`, width saved per screen), in BMDB mode the panel opens
at half the window already showing, and an entry that names ONE texture is no
longer glued to a copy of itself - every ordinary mount. Notes:
`docs/releases/RELEASE_2_1_3.md`. New: `tests/test_stratmap.py` (43),
`tests/test_cards.py` (39), `tests/test_ownership.py` (41). Suite: 65 of 65
modules. Committed, pushed, tagged `v2.1.3` and released with the portable zip:
<https://github.com/ProJ-Yeet/medieval2-gui-toolkit/releases/tag/v2.1.3>

**Three rules are the whole safety of this release, and two of them came out of
running a scan against a real mod before writing any UI:**

1. `stratmap`: **`models_strat/residences` is skipped entirely** - the game picks
   a faction's settlement variant out of that tree by folder, so nothing names
   the file and "nothing names it" would be wrong about all 2,443 of them.
2. `stratmap`: **`x.tga` / `x.tga.dds` / `x.dds` are ONE texture.** M2TW prefers
   the DDS for a line that says `.tga`. Without this the first run reported
   387 MB of Divide and Conquer's *live* art as unnamed; with it, 54 MB.
3. `cards`: the merc folder is the fallback for **any** unit, not only
   mercenaries - which is what makes one copy able to replace thirty. DaC already
   keeps 1,181 of its 1,554 unit cards there and nowhere else, and `edu.py`
   `_icon_dirs` has encoded the same rule since long before this. If that ever
   turns out to be wrong for some engine build, cards go blank and 🕑 Log → Undo
   is the way back - which is why the whole feature moves files rather than
   deleting them.

`cards.py` refuses three things by design and says so on the page: a file not
shaped like a card (the agent pictures), a unit that pins `*_pic_dir`, and a
dictionary only a `.lua` script names. `bmdb.ownership_*` refuses a fourth: an
ownership token the faction roster does not define, since an `ownership` line
may name a culture.

**v2.1.2 IS A SUBRELEASE, same standing as 14j - real features, not folded
into Phase 16 because Phase 16 (the Campaign Map Editor) is a different
program.** Three things: **porting a trait or an ancillary out of another
installed mod** (`unittransfer/portrecords.py` + `web/js/portui.js`) - the
block, the triggers that grant it and its text keys, together, because that is
what a trait or an ancillary actually is; **the M2EX per-mod flag**
(`unittransfer/modflags.py`) so a mod that runs on it stops being told about
the five engine ceilings M2EX replaces, while every other check keeps running;
and **the 3D viewer docked beside the Unit Editor and the BMDB list** instead
of taking the screen over. Alongside those, a dozen bugs found by using the
tool - the sharpest was silent: typing a brand-new trait/ancillary/minor-file
text key and its wording in the same sitting threw the wording away, because
the words box was bound to the key's value at render time rather than to the
field itself. Notes: `docs/releases/RELEASE_2_1_2.md`. New: `tests/test_modflags.py`
(18), `tests/test_port.py` (50). Committed, pushed, tagged `v2.1.2` and
released with the portable zip:
<https://github.com/ProJ-Yeet/medieval2-gui-toolkit/releases/tag/v2.1.2>

**v2.1.1 was a fix subrelease - no phase, no features.** It came out of one
user's log: a stock install lists the four Kingdoms campaign folders as mods
(they have a `data/`, their files are inside `data/packs/*.pack`), the header
auto-picked the first one alphabetically - `americas` - and every read of it
answered HTTP 500 with a traceback. The same log carried a second one: a mod
whose `battle_models.modeldb` has an entry claiming two textures and listing
one, which desynced the reader and died 400 characters later on an innocent
word. Both now answer with a sentence naming the file, and the modeldb one names
the entry, the line of the *bad count*, and what it says versus what is there.
Notes: `docs/releases/RELEASE_2_1_1.md`. New: `tests/test_broken_mod_files.py` (22).
Committed, pushed, tagged `v2.1.1` and released with the portable zip:
<https://github.com/ProJ-Yeet/medieval2-gui-toolkit/releases/tag/v2.1.1>

The rule that came out of it: **a mod's own missing or damaged file is a
`ModDataError` and a 409, never a 500.** It subclasses `OSError` *and*
`ValueError` on purpose - the best-effort guards in `factions`, `minorfiles` and
the checks already say `except (OSError, AttributeError, ValueError)`, and a
plain `Exception` subclass walks straight past all of them.

**PHASE 15 IS COMPLETE - 15a, 15b, 15c and 15d - and v2.1.0 IS PUBLISHED.**
The 3D model viewer works end to end, is committed, pushed, tagged `v2.1.0` and
released with the portable zip. Notes: `docs/releases/RELEASE_2_1_0.md`.

**Phase 16 is the Campaign Map Editor**, the flagship, and it gates 3.0.0. Run
the upstream sync before 16a - `map/` is where he is actively working.

**PHASE 14 IS COMPLETE - 14a through 14j - and v2.0.1 IS PUBLISHED.**
The suite is green: **58 of 58 modules** (15b added `test_viewer3d_http`,
22 checks after 15c; 15a added `test_mesh`, 38 checks after 15d;
14j added `test_images`, 53 checks; 14i added `test_variants_and_marks`, 82;
14f added `test_unit_view`, 25 over 8233 real pool rows; 14e added `test_edusort`,
56).

Phases 0–14 are committed, pushed, tagged `v2.0.1` and released with the
portable zip:
<https://github.com/ProJ-Yeet/medieval2-gui-toolkit/releases/tag/v2.0.1>

**14j is a SUBRELEASE of its own** (`v2.0.1`, `docs/releases/RELEASE_2_0_1.md`), unlike
14i which was folded into 2.0.0. The user asked for it as one: it is a feature,
not a correction. Read memory `release-numbering` before picking the next number.

**The repo is `medieval2-gui-toolkit` now** (14i). GitHub forwards the old
address, so an existing clone or release link still resolves, but write the new
one down anywhere it is typed fresh.

**14i is a CORRECTION PASS folded into 2.0.0, not a point release.** The user
asked for it that way: the tag, the version string and the release page all stay
2.0.0, and `docs/releases/RELEASE_2_0_0.md` carries the new work as a "The correction
pass" section rather than a changelog of its own. If a future round is asked for
as a version of its own, that is 2.0.1 - read memory `release-numbering` first.

**The 2.0.0 numbering overrode a locked decision, on purpose.** The old rule
reserved 2.0.0 for the Campaign Map Editor; the user was shown the conflict and
chose to override, because 1.9.9 shipped a unit-transfer tool and 2.0.0 is a
different program. **The Campaign Map Editor is now 3.0.0.** ROADMAP.md's Locked
decisions section carries the reasoning; don't re-propose the old rule.

**Phase 15's upstream sync is done** (2026-08-20, reviewed SHA `e6e6982`): all
19 of his new commits are campaign-map and New Map Editor work, none of it in
Phase 15's file set. One `descr_regions` correction came out of the sync and is
applied. See Upstream below.

### What 15c did - the viewer against the addon
15b's viewer drew models, and drew several of them wrong. Every fault here was
settled against `Reference/Medieval-2-Toolkit/` (Mylae's Blender addon) and
against the mods' own bytes, not by eye.

**A model is painted from the two textures GLUED SIDE BY SIDE, and the UVs
address the pair.** A modeldb entry names a main texture and an attachment
texture per faction, and the game treats them as **one image twice as wide** -
main on the left, attachment on the right - which is what the mesh's single UV
set is written against. u 0..1 is the main sheet, u 1..2 is the attachment
sheet, and the pair **tiles infinitely** outside that.

**15c got the SPACE right and the STORAGE wrong - see 15d.** The file does not
store `u` in that range: it normalises over the pair (main 0..0.5, attachment
0.5..1) and IWTE doubles it on the way into Blender. 15c passed the file's own
`u` through to a shader that halves it again, so every model sampled a squeezed
stripe of one sheet. `_read_streams` doubles `u` on read now.

So the viewer glues the two into one texture (`v3Atlas`, a 2048x1024 canvas for
the usual 1024 skins, power-of-two so WebGL will repeat it), samples at
`u * 0.5` with REPEAT on both axes, and that is the whole of it. **No code
chooses a sheet for a part and nothing is normalised into 0..1.**

This corrects a wrong first attempt in this same session, and the corrections
are worth keeping because both mistakes are easy to make again:

- **Choosing a sheet per group is wrong**, even though the addon's material
  split (`__main` / `__attach`) makes it look right. One group's art can CROSS
  the boundary - 124 groups in TATR do, e.g. `mount_eastern_armoured_horse`'s
  `Body` at u 0.41..1.38 - and any per-group rule has to put the whole of it
  on one sheet and be wrong about the rest.
- **Shifting an attachment group's u by -1 to sample a separate texture is
  also wrong**, for the same reason and because it throws the tiling away.
  UVs really do run outside the two tiles: in TATR alone **112 groups have
  u below zero and 268 have v outside 0..1**. The atlas handles all of it for
  free; a per-group shift cannot.

An entry with no attachment sheet, or one the mod does not ship, gets the main
sheet in both halves - the same fallback the addon's exporter uses for an empty
attach slot (`attach_name = plan['attach'][1] or main_name`).

`mesh._classify_sheets` still records `"main"` / `"attach"` / `"both"` per
group, but it is a LABEL for the part list, not a rendering instruction, and it
is computed the way the shader samples (`u mod 2`) so it cannot disagree with
the picture. Verified by drawing a model's UV mesh onto the glued pair at
`u * 0.5`: every triangle lands on its own art, face on face in the left half
and shoulder cape on cape cloth in the right.

**Models were mirrored - shield arm and sword arm swapped.** M2TW is
**left-handed** (right +X, up +Y, forward +Z; Direct3D), and 15b handed those
coordinates straight to a right-handed camera. Measured from the models: a
horse's head sits at +Z and its tail at -Z, and on a soldier `shield0` sits at
-X with `primaryactive0` at +X - shield in the left hand, weapon in the right,
so the model's own right is +X and a figure facing the camera was showing its
right side on the viewer's right. `uModel` negates X. For a mirror the
inverse-transpose normals want is the matrix itself, so `mat3(uModel)` stays.

**What the two group name strings ARE, settled rather than guessed.** One TATR
mesh has a group type that is IWTE's own unanswered prompt, saved verbatim into
the file: _"enter a group type: cloak"_ / _"enter a group flag (0 for required,
1 for optional.)"_. So the first string is the group TYPE, the second is the
MESH NAME, and the uint32 15b called a variant marker is **required/optional**.
That is exactly the addon's `objectname__comment__opt` - IWTE joins the two
with `__` and appends `__opt` when the flag is 1. The parts panel now folds by
type (case-folded: nineteen meshes across the two mods spell the same part
`Arms` and `arms` in ONE file), spells the engine's fixed equipment vocabulary
out from the addon's `PART_PREFIXES` ("Secondary weapon - drawn", not
`secondaryactive0`), tags parts the mesh flags optional, and starts with
`shieldpassive*` and `secondaryactive*` switched off - the same call the
addon's importer makes in `hideVariations`.

**Randomize variations**, a button at the top of the panel: a variant per part
and a coin toss on the optional ones, which is what the game does filling a
unit out of one model.

**The V axis was NOT wrong** - 15b had it right, and this was checked properly
this time rather than by a luminance heuristic: drawing the head groups' UV
boxes on a Lossarnach noble's sheet puts them exactly on the faces painted
along the sheet's TOP edge (v 0.00..0.10), and the same for every body and
skirt group. `v=0` is the top. Flipped, the model renders as garbage.

**The backdrop is an environment, not a flat near-black.** One `v3Env()`
function - sky above, warm ground below, a bright band at the horizon - paints
the background AND lights the model, which is the part of an HDRI that matters
for an inspection viewer without shipping a megabyte of `.hdr` and a decoder.
Plus a mid-tone curve, because unit art is sRGB and a linear multiply of 0.5
lands far darker than half-lit looks: dark armour on a dark field was a viewer
of silhouettes. **Turntable is now "Rotate" and starts OFF.**

`test_viewer3d_http` is 22/22 (the payload now has to say which sheet each
group draws from and whether it is optional); `test_mesh` was 34/34 here, with
its UV assertion widened from `[0,1]` to the two u tiles - which passed
vacuously, because nothing was reaching the second tile yet. 15d is what made
that assertion bite.

### What 15d did - two decode bugs the user caught in Blender
Both were found the same way and it is the way to find the next one: the user
opened the same models in Blender through Mylae's addon and put its picture
beside the viewer's. Neither bug was visible as "broken" - both looked like a
viewer that sort of worked.

**The UVs were squeezed into one sheet, and every part wore the wrong art.**
The file normalises `u` over the two-sheet PAIR: main is 0..0.5, attachment is
0.5..1, tiling with period 1. Everyone downstream of IWTE speaks the DOUBLED
version of that (main 0..1, attachment 1..2), which is the space the addon
enforces in `export_checks.checkUVSpace` and the space 15c wrote the viewer
against - so the file's own `u` met the shader's `u * 0.5` and halved twice.
`mesh._read_streams` doubles `u` on read, so everything this tool hands out is
in the addon's space and nothing else had to change. Measured before believing
it: across 900 TATR models, **1,092 of the 1,179 weapon and shield groups sit
in u 0.5..1** - the half an attachment sheet exists for - with bodies, heads
and beards packed into 0..0.5. Verified by drawing each group's triangles onto
the glued pair: face on face, scabbard on scabbard.

Side effect worth knowing: `_classify_sheets` was labelling **every** group
`"main"` before this, because nothing ever passed u 1. The part list's "attach
sheet" / "both sheets" tags only started telling the truth here.

**The packed normals are `D3DCOLOR`, not signed bytes.** Unsigned, biased around
127.5 (`b / 255 * 2 - 1`), stored **z-y-x** with a pad byte last. Read as signed
bytes over 127 in x-y-z order - 15a's guess, and the obvious one - the vectors
come back 0.74..1.43 long with **half of them pointing away from their own
faces** (mean dot -0.11). That is what the dark blotches and hard seams were.
Decoded properly: unit length to within 0.004, mean dot **+0.897** against the
face normals computed from the positions, 4 of 6,783 opposed.

`test_mesh`'s normal-length bound was **0.9..1.2, which the broken decode passed
at 1.08** - it is 0.98..1.02 now. Also added: the reference horse must use both
u tiles (catches forgetting to double, and doubling twice), and its saddle must
classify `main`, its rear barding cloth `attach`, its body `both`.

**The lesson for the next format bug:** a plausible decode that renders
something is the dangerous case. Both of these were settled by measuring the
decode against a second source - the face normals the positions imply, and the
addon's own UV convention - not by looking at the canvas.

### What 15b did
**`web/js/viewer3d.js` draws the model, in plain WebGL, with no library.** The
user chose that over vendoring three.js: a static textured model needs one
shader, an orbit camera and a texture bind, and 600 KB of someone else's dist/
in a project whose whole point is that it has no build step is a bad trade.
About 400 lines, and the only maths in it is perspective and look-at.

**Three routes, all in `server._model_route`:** `/api/model` (the picker - LODs
and skins, and which of them the mod actually ships), `/api/model/geometry`
(one LOD as a binary payload) and `/model_texture` (one skin as a PNG).

**The geometry goes over as ONE binary blob, not JSON.** `mesh.geometry_payload`
writes `"M2GT"`, a JSON header for the structure, then the arrays raw, padded so
the floats stay 4-byte aligned - the page views each one in place with no copy
and no parse. JSON would have been about six times the bytes.

**Two real bugs were found by looking at pixels rather than at the screen**, and
both would have shipped as "the viewer sort of works":

- **The V axis was upside down.** WebGL's habit is to flip an uploaded image
  because OpenGL puts v=0 at the bottom; M2TW is a Direct3D game and puts it at
  the top. Flipping sent 62% of a real horse's vertices onto empty black space.
  Measured by sampling the texture at the mesh's own UVs: mean luminance 48
  against 16, pure black 2% against 62%.
- **The camera orbited the wrong axis.** I had assumed Z-up. **Models are
  Y-up** - across six DaC soldiers the `Head` group's centroid sits ~1.4 above
  the `Legs` group's in Y and level in X and Z. Orbiting Z lays every man in
  the game on his side. Now written into `mesh.py`'s docstring so nobody
  re-derives it.

**The variant problem is the thing that makes this UI worth having.** A model
carries several heads, helmets and shields and the game picks one per soldier;
drawing them all puts nine helmets on one orc. `gundabad_pale_uruk_new2` has 27
groups and the viewer draws **12** - one per part, the rest offered in
drop-downs. Verified in the browser against the real DOM.

**Skins are deduplicated rather than listed per faction** (`mesh.entry_view`).
Entries routinely list 29 factions against one texture; 29 identical rows told
you nothing. One row per distinct skin, labelled "portugal (Remnants of Angmar)
+28 more". _15c changed what a "skin" is - see below._

**`icons.py` grew two things** both of which everything else can now use:
`.texture` files unwrap to DDS through `sprites.texture_to_dds` before Pillow
sees them, and `png_bytes(src, max_side)` shrinks on the way out (a 2048 skin
served at 1024 is 4 MB instead of 16, and `max_side` is part of the cache key).

Verified in the real app, not just in tests: the button on a real DaC model
card, the viewer opening from it, 4 distinct skins each loading a different
1024² texture, wireframe drawing with no GL error, and the model card restored
on close.

### What 15a did
**`unittransfer/mesh.py` reads a battle model, and the read is falsifiable.**
`read_mesh(path)` returns a `MeshFile`: one shared vertex pool (positions,
normals, UVs), the groups that index into it, the bone names, and the LOD block's
name. `probe(path)` tells a `.mesh` from a `.cas` without decoding either.

**Two things ROADMAP.md said about this phase were wrong, and the plan followed
the files instead.** There is no loader to port: the Blender addon in
`Reference/Medieval-2-Toolkit/` never parses a model, it writes an IWTE task
file and shells out to `IWTE.exe` (`tasks/iwte_run.py`). And upstream's
`src/lib/casCodec.js` - the "port-concept" entry in the manifest - documents
`.mesh` as "uint32 version, uint32 submesh count, 32-byte vertices", which
matches no real file and cannot parse one. **A `.mesh` is a
boost::serialization binary archive**, which is why: boost writes a class
descriptor the first time it meets a type and only the class id afterwards, so
the same record is two bytes longer on its first appearance and no fixed-stride
reader can work. The format is written up in full at the top of `mesh.py` -
group table, the eleven vertex stream types with their strides, the bone table -
and that docstring is the spec now, because nothing else is.

**What proves it: reaching the bone table.** One wrong stride anywhere before it
puts the table outside the short window it is looked for in, and the count read
there lands on nonsense. **4,700 of the 4,702 `.mesh` files in the two test mods
decode** - every unit model, mount, settlement piece and siege engine in Divide
and Conquer (3,500 of 3,500) and Third Age Reforged (1,200 of 1,202) - plus the
seven reference templates. The two exceptions are sky domes that hold SEVERAL
models one after another; they are refused by name rather than half-read.

**There are two vertex formats, and finding the second one cost the most time.**
A skinned model (soldiers, mounts, settlements) packs normal, tangent and
binormal into three signed bytes and a pad; a static one (siege engines, sky
domes) writes them as three floats - same stream type numbers, four bytes a
vertex against twelve. The archive header is four words in the first and three
in the second. Neither is announced anywhere, so `_read_header` and
`_resolve_stride` both try the alternatives and keep whichever leaves the rest
of the file readable. **A sweep of one folder will not find this**: everything
under `unit_models` is the skinned form, and `data/siege_engines` is the only
place in either mod that is not.

**What is NOT decoded** is the block that closes the file: a per-LOD material and
attachment record, 519 bytes in every unit model. Its name is read
(`characterlod0`), its length is on `MeshFile.trailer`, and nothing the viewer
draws is inside it.

**`.cas` was asked for and did not land, and that was the agreed fallback.**
`probe` identifies one and `read_mesh` refuses it by name, but there is no `.cas`
geometry reader. It is not a variant of `.mesh` - it opens with the float `3.2`
and is a whole 3ds-max scene export: frame rate, key times, a node hierarchy
(`Scene Root`, then bones), animation tracks, then the mesh, then the material,
with `textures\…\.tga` in the last 60 bytes. That is a second job the size this
one was, and it belongs to **16e**, where the roadmap always had the strat
preview. The reconnaissance is written down at the bottom of `mesh.py` so 16e
starts from something.

**For 15b:** the geometry is renderer-ready as it stands. Indices are GLOBAL
into one pool, so a group is a face range, not a mesh of its own - draw the pool
once and issue one index range per group. Several groups share a group TYPE
(`Body`/`horse_body_01`, `_02`, `_03`) and are variants of one part, and drawing
all of them at once stacks three heads on one soldier: pick one variant per part.
`MeshGroup.flag` is not that - 15c showed it is required/optional - and
`MeshGroup.sheets` LABELS which of the entry's two textures a group's art
lands on, without being a rendering instruction: the two are glued into one
image and the UVs pick by themselves.
Textures need no new code - `sprites.texture_to_dds()` then Pillow reads DXT1,
DXT3 and DXT5 out of a real `.texture` at 1024² and 2048², which is the whole
texture path. `dev/diagnose/meshdump.py` is the debugging tool: `--sweep <folder>` over
a mod, `--raw <file>` on one that will not open.

### What 14i did
The list that came back from actually using 2.0.0. Ten items, no new direction.

**Two of them were real defects with a single cause each.** "Open file location"
opened Documents, every time, for everyone: `explorer /select,<path>` was passed
as an argument LIST, and `subprocess.list2cmdline` quotes the whole
`/select,C:\…` token the moment the path has a space in it - Explorer then fails
to parse the switch and falls back to the default folder. Every real mod path has
a space in it. It is one command STRING now, with the path quoted inside the
switch. And Ctrl+Z did nothing in the Code View, because undo.js takes the
keystroke whenever an editor is open and restores a snapshot of the BOXES; the
pane keeps its own stack now, and an empty stack hands the keystroke back to the
editor so undo walks out of the text and into the form.

**The freeze report was `bldRenderBody` throwing on a null.** Every panel that
takes the dialog over leaves `#bldBody` out of the document, and the throw came
out of an onclick - so it killed that click and everything after it. `bldTouched`
now returns early for any stashed panel, `bldRenderBody` returns early with no
body at all, and the stale-`state.bld` paths around the settlement filter, the
level list and the faction picker are closed with it.

The rest: the sidebars fold (every `<h3>` in every `aside.filters`, wrapped by
reading the markup rather than by hand), a ＋ on the tier Variant, Abilities
merged into **Weapons & abilities**, the cleanup dialog's banner format made
editable with a live sample, the ordering screen rebuilt as a list of units with
tier / variant / **classification** drop-downs filled in from what was detected,
**⇄ Compare city / castle** on the building editor with per-unit and whole-line
mirroring, one set of names for the three recruitment numbers (**Initial Pool /
Replenish Rate / Max Pool**), the recruitment row split over two lines so the
`requires` clause has room, the building Code View following field edits at last,
the faction sort lifted out of the drop-down it sorts, unit cards on the voice
rows, and a prose sweep that took ~300 clause-joining em dashes to zero.

New server surface: `GET /api/buildings/variants` (one line beside its twin,
tier by tier) and `marks` / `style` on `/api/edu/sort/plan|apply`. New marker
key `special=` on `;@m2gt`, read by `edusort.special_of`.

### What 14j did
**Every picture the tool draws can be replaced in place, and every picture can
say where it lives on disk.** Before this, one picture in the whole toolkit
could be swapped: the unit card, through the editor's own staged import.

**What made it small is that the page hands back the `<img>`'s own `src`.**
Every picture on every screen is painted through `/icon` or `/building_icon`,
and that URL is a complete description of the question the server answered - so
one engine (`unittransfer/images.py`) and one dialog (`web/js/images.js`) cover
unit cards, info cards, ancillary pictures, faction art, the Minor Files pips
and settlement cards, and building icons.

Two ways in: a delegated **right-click** menu on any `<img>` served by those two
routes (which is what reaches the thumbnails in lists and grids), and a **✎ plus
a button pair** on the screens where the picture is the subject.

The **resolution warning** is the thing that was asked for: the confirm dialog
puts both pictures side by side at the size each really is and names both sizes
when they differ. A warning, never a refusal. Three more rules fall out of the
formats: a `.png`/`.jpg` is re-encoded as a 32-bit `.tga`; a same-stem sibling
in the other native extension is removed so two files cannot answer to one name;
and **a unit card fans out to every faction folder that holds one**, because the
game looks it up under the *player's* faction folder.

**Borrowed art creates rather than overwrites.** A building icon or ancillary
picture the mod does not own is served out of the vanilla UI, so a replacement
writes the mod's *first* copy at the path the game looks for - which is the
"drop a .tga in to override it" the building browser had only ever said in a
tooltip.

New server surface: `POST /api/image/plan | /replace | /reveal`. The write goes
through the same backup + log record as every other job, so it is in the log and
undoes like a transfer. `tests/test_images.py`, 53 checks, builds its own folder
of pictures - only the fan-out section needs a mod installed.

### What 14f did
The unit view was already the screen that gathered every building line training
one unit; what it could not do was any of the things you go there to do.
Requires is editable from the unit's side now, through the same dialog and into
the same save. A **Twin** column says whether the city/castle counterpart trains
the unit **at the facing tier**, with a `⇄` that stages the pool across -
**239 rows in DaC diverge and none in Reforged do**, which is what makes the
column worth its width. The panel got a **read-only Code View**, the three
recruitment numbers got **names** (Immediate recruitment, Replenish rate, Max
pool), the BMDB Editor became the **BMDB + Sprites Editor**, and Minor Files
finally shows the pips, icons and cards it had only ever shown as file paths.

Two bugs in shared machinery came out of it, both ours: `bldTouched()` re-drew a
form that was not on screen, and the clause dialog shared one stash slot with
the unit view that can open it - so a clause edit wiped the building editor
underneath. Both fixed; see ROADMAP.md's 14f outcome.


---

# Decisions, archived

`STATE.md`'s Decisions list is append-only and had reached 53 entries. What
follows is everything dated before 2026-09-05, newest first, moved here on
2026-09-05.

Two of them graduated rather than being archived and now live in `ROADMAP.md`'s
Locked decisions, where a session will actually read them: **a rule with no
evidence reports nothing**, and **a baseline shows and stops blocking; it never
hides**. Two more were already locked there under different wording (Pillow
only, and the browser never parses a TGA). They are left in the list below as
well, because a dated entry is the record of when the call was made.

Moved from `STATE.md` when 22c took the list past ten (2026-09-11):

- 2026-09-11: **The first line of a crash log is the one to read.** B1 was filed
  as "no settlement block", and the log's own first line - the game finding the
  new pixel colour and not the record - named the bigger half.

Moved from `STATE.md` when 22b took the list past ten (2026-09-11):

- 2026-09-11: **A list something is picked from is part of the feature, and
  "the picker already exists" is a claim to measure.** D14 was filed as a
  cosmetic browser over a picker two documents said was already there. There was
  no picker - every route took a campaign and nothing ever sent one - and the
  list it would have been built on read only the top level of
  `world/maps/campaign`, hiding a whole second campaign in all three installs
  here. **This is 19b's lesson twice running: a claim that is nearly true is
  what the next session builds on.**
- 2026-09-11: **The moment a name can come off the page it needs one choke
  point.** `campstrat.campaign_rel` is the only conversion from a campaign name
  to a path under `world/maps/campaign`, and `strat_path`,
  `campfiles.campaign_dir`, `campevents.events_path`, `winconds.path_for`,
  `mapquery.Facts` and `mapcheck.Check` all go through it. A nested campaign IS
  a name with a separator in it, so the rule is not "no separators" - it is
  "no step that leaves the folder".

Moved from `STATE.md` when 22a took the list past ten (2026-09-11):

- 2026-09-11: **A key built out of a campaign's name is built out of its leaf.**
  Measured on Divide and Conquer, whose `custom/Shattered_Alliances` is keyed
  `SHATTERED_ALLIANCES_*` in `campaign_descriptions.txt` and not by the path it
  is reached through. 18a could not be wrong about this in practice because
  nothing offered a nested campaign; 20b did, so it had to be corrected first.

Moved from `STATE.md` later on 2026-09-11, when the map hover fix took the
list past ten:

- 2026-09-11: **A search box is not a filter panel, and it answers out of what
  the screen already has.** 16g's twenty-four filters are for a question; T8 is
  for a name you already know, so it is one box, three tiers, no fuzziness, and
  no request per keystroke. What that cost was two short strings a region on the
  manifest - the words the player reads - because a box that only matches
  `Anorien_Province` is a box only somebody who has read the files can use.

Moved from `STATE.md` on 2026-09-11 again, when 21 took the list past ten:
the 2026-09-10 entries and the oldest of 2026-09-11, newest first.

- 2026-09-11: **A preset is a place-free copy of the layer stack.** 16d's ruling
  about what `map_layers` keeps applies whole: the layers, their order, their
  opacity, the punched colours and the colouring are habits; the zoom, the pan
  and the selection are a place. So `cmapSaveLayers` was split and
  `cmapLayerState` is the one snapshot both the remembered stack and every
  preset are copies of.
- 2026-09-10: **A different way of reading a layer is not another layer.** The
  stack is the ten files the map is made of: it is what T11's ten number keys
  count, what the draw order orders and what `check_layers` validates. So 20a's
  river overlay and its height transparency are controls on the row of the layer
  they are a reading of, not entries beside it. `cmapMask` is where such a
  reading is implemented, and `cmapModeKey` is what both it and the composite
  cache on.
- 2026-09-10: **"Darker means more transparent" is a rule about order, not about
  the number.** Alpha = the grey itself draws half of both installed maps'
  land at under 13%, because the median land tile is 32 of 255. The ramp T2
  ships is the land's own distribution - monotonic, so darker is still more
  transparent, but spread over the heights the map actually has. A reference's
  rule can be right about the direction and useless about the scale, and that is
  found by measuring rather than by implementing it.
- 2026-09-10: **A key a screen prints has to be a key the server assigned.**
  `campmap.HOTKEYS` travels out with each layer in the manifest and the panel
  prints what it was given, so a layer added or reordered cannot leave the badge
  and the handler disagreeing.

Moved from `STATE.md` on 2026-09-11, when B1 took the list past ten again:
everything dated 2026-09-09 and before, newest first. The cut-as-it-lands
entry among them was suspended the same day.

- 2026-09-09: **A rename is position-aware; a token walk is not good enough
  here.** `unitrefs.py`'s rule - rewrite the token wherever it stands alone -
  works over unit types and corrupts these three namespaces. Divide and Conquer's
  settlement `Eregion` is also a hidden resource on twenty other regions' flags
  line **in the same file**, and settlement names matched in sixty files across
  the two installed mods. Every file is asked which of its *lines* may hold a
  name of this kind, through the module that owns it.
- 2026-09-09: **A clone reports what a rename must follow, and that is not an
  inconsistency.** `factionclone.REVIEW_FILES` are files where naming the donor
  is a judgement - adding a clone to `and FactionType sicily` rewrites a boolean.
  A rename adds nothing: the condition already exists and already means this
  faction. So traits, ancillaries, prebattle speeches, missions and guilds are
  rename sites. `descr_strat.txt` is the mirror: a clone refuses it because there
  is nothing to copy, a rename must follow it because the block is there.
- 2026-09-09: **Cut every change as it lands, and let the change pick the
  lines.** The user's standing instruction: no asking, and no letting phases pile
  up the way 18a, 18b and 19a did. Map-only work is **the beta alone**; anything
  touching the rest of the toolkit is a subrelease, which is both lines.
  `HANDOFF.md` rule 1 carries the steps.
- 2026-09-09: **A round trip is not a proof that a format is understood.**
  `minorfiles.parse_names` reproduced `descr_names.txt` byte for byte while
  reading a `surnames` heading as a character name, because a line it misfiles
  is still a line it writes back. 19b found the same shape in prose rather than
  code: three places said `descr_strat.txt` points at a settlement's name, and
  measured over both installed mods it does not. **A claim that is nearly true is
  what the next session builds on.**
- 2026-09-09: **One save per file, unless one act spans several.** 18a's rule
  stands; the exceptions are a record being created and now a rename, where an
  undo of half of it leaves a mod that will not load.
- 2026-09-07: **A value can be the thing with no evidence, not just a file.**
  Vanilla writes `region the sea` in two disaster blocks and there is no such
  region in `descr_regions.txt`. `campevents.SEA_REGION` is the exemption.
- 2026-09-07: **A repeatable key needs two descriptions of one edit** - the
  positional splice for the disk (smallest diff) and the multiset difference for
  the dialog. `campevents._list_changes`.
- 2026-09-07: **A file whose definition keyword is also an effect keyword is
  told apart by word count, not by section.** `triggers.DEFINITION_WORDS`.
- 2026-09-05: **Future work gets a phase number; a version number is assigned
  only when something is cut.**
- 2026-09-05: **A finished phase leaves the roadmap** - write-ups to
  `ROADMAP_ARCHIVE.md`, session logs to `STATE_ARCHIVE.md`, in the same commit
  that marks the phase done.

- 2026-09-04: **A rule with no evidence reports nothing.** The validator's
  rules that need a vocabulary ask for it first and, when the file is not on
  disk, say which file would let them run instead of reporting everything as
  missing. The stock game's data is packed, and reading "no climate is
  declared" as "every climate colour is undeclared" reports 11 faults and
  55,755 tiles against a map that ships with the game and works.
- 2026-09-04: **A finding is identified by what it is about, never by where it
  is written.** `mapcheck.Finding.key` hashes the rule, the file and the thing
  (a region's name, a tile's coordinates, a resource's name and position) and
  never a line number, which is what lets a stamped baseline survive an edit
  above it. Without that, one inserted comment would make every finding below
  it new and the baseline worthless.
- 2026-09-04: **A baseline shows and stops blocking; it never hides.** A mod is
  somebody else's work with somebody else's bugs in it - vanilla's own map has
  62 findings - and a tool that refuses to save until 40 inherited faults are
  fixed is one nobody uses twice. A tool that hides them is one nobody believes.
- 2026-09-04: **A rejoin is a loop, not a junction.** Vanilla has 26 river tiles
  with three cardinal neighbours and every one is an ordinary tributary, so
  counting neighbours is not the rule. The rule is a cycle in the four-connected
  river graph, found as the edge that closes it, and vanilla has none.
- 2026-09-04: **A rule the paint tool also enforces exists once.**
  `mapcheck.marker_faults` is the only copy of the four marker rules; the
  new-province wizard calls it. Where the two differ - an inland port is a
  warning while the pixel can still be moved and a fatal once it is on the map -
  the difference is written at the place it is made.
- 2026-09-03: **The map editor is Python with Pillow, and the reason is a
  measurement.** All ten of DaC's TGA layers decode in under 100 ms, the
  unique-colour census is 6 ms and the region label image 5 ms; a map is capped
  at 510x510 by `descr_terrain.txt`. The reference tool's lag is repeated work,
  not a slow language, so numpy and a C extension both buy nothing and cost the
  zero-build-step rule, a second dependency and release-zip size.
- 2026-09-03: **The browser never parses a TGA.** Python decodes, serves PNG and
  owns the canonical pixel buffer; the browser paints a local preview and posts
  stroke operations. That is the "one engine" rule, and it is what makes undo,
  backups and server-side validation possible at all.
- 2026-09-03: **A reference tool's parser is evidence, not truth.** Mylae's
  `parseDescrRegions` drops every DaC region, because DaC writes a `legion:`
  line and he hard-codes RGB at line offset 4. Every format rule taken from the
  references was re-measured against DaC before it went into the roadmap.
- 2026-08-19: **A twin is compared per TIER, never per building.** A city/castle
  counterpart that trains the unit five levels up is not the same building, and
  a column that said "yes, somewhere" would be worse than none. `unit_instances`
  pairs the blocks once per line (`pair_levels`) rather than once per row.
- 2026-08-19: **A finding is only worth showing if it can come out zero.** The
  Twin column earns its width because DaC has 239 divergent rows and Third Age
  Reforged has none - the same check over both mods is what proves it is reading
  the file rather than describing its own assumptions.
- 2026-08-19: **The one code view that is not a record is read-only BY
  CONSTRUCTION.** `pools` gathers `recruit_pool` lines from a dozen building
  blocks, so no `parse`/`render` pair is registered for it at all - the pane
  cannot be saved from because the machinery to do so does not exist for that
  kind, not because a flag says no. Its `; building` headings are the module's
  own, so it is deliberately absent from `COMMENT_MARKS`.
- 2026-08-19: **One stash slot per LAYER.** The clause dialog used to borrow the
  slot the add-unit picker and the unit view also use, and the unit view can
  open the clause dialog on top of itself - so the two took turns clearing one
  slot and the building form underneath was lost. The dialog has its own now
  (`bldClauseStash`), and how deep the nesting goes stops mattering.
- 2026-08-19: **A redrawing helper checks that its target is on screen.**
  `bldTouched()` re-rendered the building body unconditionally, which is a null
  dereference the moment anything stages an edit from the unit view. Staging
  from another panel marks the working copy and lets that panel draw itself.
- 2026-08-19: **Two files may disagree about a path prefix and both be right.**
  A resource icon is written `data/ui/…` and a religion's pip `ui/pips/…`. The
  redundant half is dropped where the picture is requested, never in a parser -
  neither file is wrong about its own format, and a parser that "corrected" one
  of them would stop round-tripping.
- 2026-08-19: **A unit tier is `;@m2gt tier=3 variant=aor`, on the line above
  the unit's `type`** (user-confirmed). One owned prefix, invisible to the
  engine, skipped by every parser the way `#` is skipped in the EDB.
- 2026-08-19: **A `;@m2gt` line directly above a `type` line starts that unit's
  block.** Otherwise a comment above `type` belongs to the PREVIOUS unit, so the
  marker would describe one unit while living inside another and be left behind
  by every transfer, replace and sort. The change is safe precisely because the
  marker is ours - no real file contains one, so no existing byte-exact
  round-trip can be affected by it.
- 2026-08-19: **The mod's own EDU banners are read before the user is asked for
  anything.** A tier is in no game file, but a hand-organised EDU has already
  written one: **907 of DaC's 916 units sit under a `;--- X TIER N CAT ---`
  banner.** The tier is harvested from there and RECORDED on the unit, which is
  also what breaks a circle - the cleanup rewrites the banners, so a tier living
  only in a banner would be regenerated from itself.
- 2026-08-19: **A table of contents is not a layout.** DaC's TOC names a
  GENERALS section and MERCENARIES / SIEGE / SHIPS sections; the file has none
  of them. All 31 generals sit at the head of their own faction's run and the
  127 mercenaries are spread from unit 11 to unit 891. Faction first, kind
  second, and only the 13 units nobody owns fall through to a shared section.
- 2026-08-19: **A section is the author's own word for it, kept as text and
  never resolved to a faction slot.** Only 146 of DaC's 916 banner names match a
  localised faction name (a modder writes `CRAG`, `DORWINION`), and `ownership`
  cannot stand in because most units list a dozen factions and the line is a
  set, not a ranking. Section ORDER is likewise taken from where it is expressed
  - the median position of each section's units - not from
  `descr_sm_factions.txt`, which is a genuinely different order. Together these
  took DaC from 44% of the roster moving to 15%.
- 2026-08-19: **An untiered unit is never handed a tier by the banner written
  above it.** Its banner is written without a `TIER N`, because reading one back
  would move it out of the untiered group on the second run and cost the sorter
  its idempotence.
- 2026-08-19: **A hand placement is recorded, not just applied.** The ordering
  screen writes `order=N` onto the units it places so the NEXT cleanup honours
  them. A placement the following run silently undoes is a screen that wasted
  the user's time.
- 2026-08-19: **The tier is on the identity tab and deliberately NOT in the
  guided view.** The guided view is a view of real EDU field lines; a value the
  engine never reads does not belong among them, and putting it there would
  blur the distinction the "toolkit only" badge exists to make.
- 2026-08-19: **A byte-order mark is skipped for reading and KEPT for writing.**
  `keyblock.BOMS` / `without_bom` is the one definition, and `code_of` - the only
  function that turns a line into a keyword - drops it, which is safe precisely
  because nothing splices `code_of`'s result back. Stripping it on READ would
  have quietly rewritten the first three bytes of the user's file; this tool
  reads a file, it does not repair it behind their back.
- 2026-08-19: **"Not shipped here" is not the same as "missing".** A check may
  only assert the harsh reading when it can see the thing that would disprove it.
  The ancillary image check asserted a blank slot against a store of BUILDING art
  that could never hold an ancillary picture - 58 false findings across the two
  mods. When the evidence is not there the tool says so once, with the count and
  the way to get the check back, not 56 times.
- 2026-08-19: **A parser reads line endings the way its writer writes them, and
  the two are stated together.** `projectiles`, `mounts` and `engines` read exact
  (`keyblock.read_text`) and write exact (`write_text(..., exact=True)`); the rest
  read and write translating. Mixing the two turns every CRLF into CRCRLF. A block
  appended from a SOURCE mod is rewritten to the DESTINATION file's own ending
  (`keyblock.newline_of` / `to_newline`).
- 2026-08-19: **What must be forgotten is derived, never listed.**
  `Mod.drop_caches()` walks the class's own `cached_property` set. The two
  hand-written lists it replaces had drifted to 17 and 14 of 23, and
  `ownership_factions` was answering out of an EDU that had already been replaced.
- 2026-08-19: **A test names the mod it PREFERS, never the mod it requires**
  (`tests/_realmod.pick`). A suite that dies because a mod is not installed tells
  you nothing, and its silence is indistinguishable from a pass - three suites
  had been hiding two real defects that way.
- 2026-08-19: **The audit's two mention maps are not interchangeable, and no
  longer share a name.** `name_mentions` is keyed by modeldb ENTRY name with a
  row per name; `_mount_mentions` is keyed by MOUNT name with a bare filename.
  `mount_audit` took the first as a parameter and then shadowed it with the
  second, so its two model-keyed lookups read the mount map - wrong answers for
  `frees_model`, and a hard `TypeError` out of `mention_file` the moment a mount
  and an entry shared a name (four do in DaC, which is why `test_eop_and_lua`
  could not get past its first audit). The mount map is now `by_mount` and each
  lookup takes the map its key belongs to. `mention_file` reads either shape,
  because both maps are legitimately passed to it.
- 2026-08-19: **Hiding is a pair, not a filter.** The code view drops the
  comment-only lines from what it SHOWS, and the server rebuilds the real bytes
  from the view plus an opaque `hidden` list before anything parses or saves.
  The page still never learns what a comment looks like in a game file, and
  `buildings.py`'s rule - every one of the 7203 commented lines goes back byte
  for byte - is kept by construction rather than by care.
- 2026-08-19: **A hidden line is anchored to the KEYWORD of the line it sat
  above**, then to that line's exact text, then to its index. Anything else and
  typing a new value into the line below a comment moves the comment.
- 2026-08-19: **The tool's own layout pass is not the user's change.** The code
  view lines a record up as it opens; that is remembered separately (`cv.auto`)
  so the dialog is not "dirty" for having been looked at, while a save that
  happens for any other reason still writes the tidied block. A view that
  reports unsaved work you did not do is worse than a ragged file.
- 2026-08-19: **A paired row is written in the pair's order, not the file's.**
  `GF_PAIRS` decides which cards share a line; the group is emitted where its
  first member appears. It is the only place in the guided view where a card's
  position comes from anything but the file, so it is guarded by name.
- 2026-08-19: **Rows are placed from spans, never by counting.** Raw-lines mode
  lines each box up with the file line the SERVER says it came from. Counting
  rows drifts the moment a block has a `type` line, a hidden comment or a repeat
  - which every real block does.
- 2026-08-19: **A reveal is mod-relative.** `POST /api/reveal` takes a mod and a
  path under that mod's data folder and resolves it there; it never accepts an
  absolute path from the page.
- 2026-08-18: A startup check failing exits **2**, not 1, so the launcher points
  at the printed checks instead of guessing at a cause.
- 2026-08-18: "Could a server bind this port?" is asked by **binding** it. A
  connect cannot answer it: with a timeout set `connect_ex` returns the same code
  for a closed port and a wedged listener, and a closed loopback port can time out
  rather than refuse.
- 2026-08-18: A restart in place spawns the replacement FIRST (with `--wait-port`)
  and lets go of the port after. Stopping first ends the process before it can
  spawn anything.
- 2026-08-18: `config._read_json` tells **gone** from **busy**: the last-read
  fallback is for the moment `os.replace` makes a file unopenable, not for a file
  that has been deleted (audit §1.5).
- 2026-08-18: The log is **paged** - `/api/log` answers with a window plus the
  counts a filter needs, and computes `newer_count` itself, because "revert to
  here" was the only reason the page ever wanted the whole file.
- 2026-08-18: **The log records the user's actions too**, batched through
  `/api/activity` and written as untrusted text. A record of effects with no
  causes cannot be read back.
- 2026-08-18: An editor takes an undo baseline (`undoReset()`) at the point its
  working copy exists. Without one the first edit becomes the baseline, which is
  how five editors ended up looking as if Ctrl+Z was broken.
- 2026-08-18: **A cache never lives next to the app.** `config.cache_dir()` puts
  derived data in `%LOCALAPPDATA%`, because the app can be unzipped into OneDrive
  and a synced cache file can take 79 seconds to read or fail outright.
  `config/` stays put - it is the user's own data, not derived.
- 2026-08-18: **Traffic is liveness.** Any request keeps the server up; the
  heartbeat only still proves that a page really rendered. A heartbeat can be
  starved by the page's own requests, and the watchdog was killing live sessions.
- 2026-08-18: A resolved mod is trusted for one second before its files are
  re-checked (our own writes call `invalidate()`), and every load takes a
  generation and an abort signal - a superseded load is dropped, never painted.
- 2026-08-13: V2 architecture locked - vanilla-UI ports only; shared 2-way Code View widget built once (Phase 4); rebrand everywhere except GitHub repo name; version stays 1.x until Campaign Map lands (=2.0.0).
- 2026-08-13: Author permission obtained for reference-tool reuse; no licensing blocker.
- 2026-08-18: Every note in the UI is a lead line plus points (`docPoints()`), not prose joined by em dashes. Em dashes stay in code comments and in short appositives.
- 2026-08-19: **A measurement is fixed before the thing it measures.** 14g opened
  on "115 hits"; six of them were writing and the rest were
  `dev/checks/prose_check.py` failing to stitch the `+` continuations its own
  docstring promised to stitch, reading `\'` as the end of a string, and taking
  inline CSS for prose. Rewriting 90 correct sentences to please a broken reader
  would have made the code worse and the next count meaningless.
- 2026-08-19: **A list is not a sentence, and neither is a fragment.** The `syn:`
  lines name a record's value slots in file order and every word in them is an
  EDU term that is lower case by definition; a string spliced into a sentence
  built at render time cannot be judged on its own first letter. Both are now
  rules in the checker, alongside the older "a label is not a sentence".
- 2026-08-18: A vocabulary the mod's own file declares is read from that file, never hardcoded - banners were the last EDU list breaking that rule.
- 2026-08-18: A test that measures a shipped mod reports the finding and asserts only OUR behaviour; it never fails because a mod has a bug.
- 2026-08-18: `#` at the start of an EDB line is a modder's annotation, not a keyword (the file's comment marker is `;`) - skipped by every parser in buildings.py, preserved verbatim on write.
- 2026-08-18: A count measured over installed mods is load-bearing only when the code leans on it. `plan_new_tree` writes an empty `plugins { }` because every real one is empty, NOT because every line has one - Third Age Reforged omits it on 45 of 112 and runs.

---

# The last per-phase status table, and the notes under it

`STATE.md` used to carry a Phase status row for every phase ever finished, each
with a paragraph of detail in it, plus an In-progress section that had not been
true since Phase 14. Both are below as they stood on 2026-09-05, kept because
several rows carry a measurement that is not written down anywhere else.

## Phase status
| Phase | Status | Note |
|---|---|---|
| 16 - Campaign Map Editor (V3.0.0) | **16a-16f done, 16g next** | Scoped 2026-09-03 from four references into eleven sessions, 16a-16k, with V3.1-V3.3 as future releases. Pillow only, no numpy and no C extension - measured, see ROADMAP.md Phase 16. **16a and 16b landed 2026-09-03**: `maptga.py`, `mapvocab.py`, `campmap.py` (62/62) and `campstrat.py` (75/75). The whole read half of the engine is done and every file it touches round-trips byte-exact. **16c landed 2026-09-04**: `web/js/campmap.js`, the manifest and PNG half of `campmap.py`, `/api/map` and `/api/map/layer`, `test_campview.py` (50/50) over vanilla's map as well as DaC's; a pan frame is 0.02 to 0.18 ms and the picked pixel is exact. **16d landed 2026-09-04**: the layer stack remembered on `/api/settings`, `layer_legend` and the `BLANK` table that turns a layer into an overlay, `probe_pixel` over all ten layers, region adjacency, and the editable `descr_regions.txt` record with its Code View, its religion rule and its undo - `test_campedit.py` (85/85) over both maps, and every record of both re-renders byte-exact. Each is written up in its own section above. **16e landed 2026-09-04**: `campaint.py` and `web/js/campaint.js` - five tools, region-colour snapping, closed palettes, the measured water brush, unlimited undo over pixel deltas, and Mylae's three-step new-region wizard; `test_campaint.py` (95/95 here, six more per
additional installed map), every painted layer byte-identical outside the painted tiles and an undo that restores it byte-exact. **16f landed 2026-09-04**: `mapcheck.py` and `web/js/mapcheck.js` - 30 rules each carrying its source and each with a broken map under test that only it may catch, fingerprinted findings so a baseline survives an edit above them, and Geomod's three debugger actions written through one backup set; `test_mapcheck.py` (82/82), 609 ms on DaC and 120 ms on vanilla, and it reports the Ragusa port bug in the stock game. Still to come: 16g-16k; **not** `stratmap.py`, which is a different concern |
| 15j - resizable panels, the strings warning, no em dashes | **done** | **v2.1.11.** `rsz*` in `core.js`: `resize:vertical` on every scroll box the stylesheet declares (found by reading `document.styleSheets`, 31 selectors, `.wpop` and `.modal` skipped), `resize:both` on `#modal`, a `.drawergrip` bar on the right-pinned drawer, sizes in `pane_sizes` on `/api/settings`. The two real problems are `max-height` outranking a dragged `height` (cleared on capture-phase `mousedown` at the corner) and wholesale re-renders throwing the result away (a `MutationObserver`, coalesced on `setTimeout` rather than `requestAnimationFrame`, because an occluded window gets no frames). Nothing is pinned until it is dragged. Plus the strings list's stale-`.txt` warning rewritten with a `qm()` card, and 4176 em dashes swept out of 171 files with `ANY_EM` added to `prose_check` to keep them out. `test_web_modules` 10/10; verified in-browser (pin, save, survive re-render, reopen at the saved size, double-click reset) |
| 15i - the model beside a transfer, art beside a pool | **done** | **v2.1.10.** The 3D column docks into the transfer composer (`transfer.js` `cmpPrev*`, `#cmpSplit`), listing the source unit's battle-model entries AND the base/replaced unit's out of the destination mod, grouped by mod and drawn from it - the third `v3Mount` host, same detach-across-render / one-viewer / fold-pauses rules as the editor's. Entries come off the unit LIST's fields, with the `armour_ug_models` rule and men-before-officers ordering. The Recruitment tab's rows and its ＋ picker carry the tier's art, keyed by the pool's OWN `requires` through `ov.faction_cultures`, with a new opt-in `any_culture` sweep in `buildings.find_icon` (`&any=1`) for the levels a mod draws for one culture only - OFF for the building browser, which is showing one culture on purpose. Row layout re-cut as two halves: tier against the name, `requires` right-aligned on its own line, and the header finally aligned with the boxes it names. `test_buildings` §11 + `test_buildings_http`; 72 of 72 modules |
| 15h - recruitment on the unit, UV layout | **done** | **v2.1.9.** `web/js/edrecruit.js` (new) - a Recruitment tab in the unit editor listing every building line that trains it, with the four pool numbers, the `requires` clause, a delete and a ＋ that adds the unit to any line and tier. **No Python**: `buildings.unit_instances` reads and `buildings.plan_edit` writes, so this is a second FRONT rather than a second implementation. The one new request shape is `also`-only - every edit in `also`, the body carrying a line name and no levels - which is also what makes `_check_recruit_limit` merge the file instead of counting three rows as a level. The clause dialog is borrowed with `kind:'edrec'`, which re-renders the editor instead of unstashing markup, because the modal holds a live WebGL column. `?building=&lvl=&unit=` opens a building in its own tab, on the tier, with the unit’s rows flashed. A save now moves EDB line numbers, so a building left open behind the editor drops its working copy and `backToBuilding` re-reads it. `test_unit_recruitment` 42/42; verified in-browser, three pools over two lines written and undone byte-exact. Plus the viewer’s **UV layout** and the mount-texture bug it found |
| 15g - add a faction, viewer UV mode | **done** | **v2.1.8.** `unittransfer/factionclone.py` (new) + `/api/factions/clone_plan\|clone_apply` + the **＋ Add a faction** dialog in `web/js/factions.js`. Clones a donor into all **twelve** files that name a slot - nine plus `export_descr_buildings` (the `requires factions { … }` clauses that let it build and recruit), `descr_sounds_accents` and `descr_faction_standing`, found by grepping the mods rather than trusting phase 11's unmeasured "nine" - plus convention-named art (`ui`/`menu`/`banners`), one transfer id for the lot. Three more files name the donor as a *judgement* (a trait named after it, an ancillary's `FactionType` operand, a prebattle speech) and are counted and reported, never appended to. Phase 11's "no create" refusal is retired; **delete stays refused** - a clone copies the donor's answer, a delete would have to invent one. `descr_strat` is reported, never written: two factions cannot start in the same settlement. Four bugs the tests caught - the mods are **CRLF** and `$` sits after the `\r` (three cloners matched nothing, two ate the `\r`); `_` is a word character in a data file and a **separator** in a text key (one boundary found 1 of 61 keys); `add_texture_factions` takes **one entry's** raw text, not the file; and a file may spell the same list two ways (`descr_faction_standing` writes `factions { … }` *and* `exclude_factions { … }`, and DaC has none of the second). `test_factionclone` 64/64 (real mods, read-only), `test_factionclone_apply` 30/30 (synthetic mod, written then undone byte-exact). Viewer **Show UVs**: paints the coordinate in the sampler's own space, 32 cells/sheet because real parts span 0.07–0.33 of u |
| 15e - port, M2EX, docked viewer | **done** | **v2.1.2.** `unittransfer/portrecords.py` + `web/js/portui.js`: copy a trait/ancillary between installed mods (block + triggers + text keys, one job); `unittransfer/modflags.py`: per-mod M2EX flag drops only the five engine-ceiling finding kinds, everything else still checked; the 3D viewer (`v3Mount`/`v3Unmount`) docks beside the Unit Editor and BMDB list instead of taking the modal over. Plus a dozen fixes, the sharpest being a silent one: a brand-new text key's wording was discarded if typed in the same sitting as the key (Traits/Ancillaries/Minor Files), because the words box was bound to the key's value at render time rather than to the field. `test_modflags` 18/18, `test_port` 50/50 |
| 0–12 | done | see ROADMAP.md for each phase's exit criteria |
| UX correction pass | done | 17 of 18 items; the 18th (prose sweep) is now finished |
| Prose sweep | done | 19 note blocks in `buildings/transfer/editor/sprites.js` rewritten as lead + points via a shared `docPoints()` in core.js |
| 13 - EDU + Sounds audit | done | `docs/upstream/audit-edu-sounds.md`; measured over 1756 real units; **nothing adopted from their code**, banners rederived from the mod's own file, two silent rewrites of ours fixed |
| EDB corpus follow-up | done | `#` annotation lines no longer read as capabilities (3 parsers + regression case); the `plugins` and upgrade-clause sweeps no longer depend on which mods are installed; `docs/upstream/audit-edb.md` corrected |
| 15a - the model decoder | **done** | `unittransfer/mesh.py` + `dev/diagnose/meshdump.py`. A `.mesh` is a **boost::serialization archive**, reverse-engineered from the files: neither the Blender addon (it shells out to IWTE) nor upstream's `casCodec.js` (its spec matches no real file) could be ported. **4,700 of 4,702 models decode** (the 2 are multi-model sky domes, refused by name), proven by reaching the bone table. Two vertex formats: skinned packs normals to bytes, static writes floats. `.cas` NOT decoded - a whole 3ds-max scene format, handed to 16e. `test_mesh` 34/34 |
| 15b - the viewer | **done** | `web/js/viewer3d.js`, hand-rolled WebGL (no three.js, user's call). `/api/model`, `/api/model/geometry` (binary payload, not JSON), `/model_texture`. **View model** on the shared model card. Parts, variant pickers, skins, LODs. Models are **Y-up**, not Z-up - caught by measuring group centroids. `test_viewer3d_http` 21/21 |
| 15c - the viewer against the addon | **done** | Four faults, all settled against Mylae's Blender addon and the mods' bytes. The main and attachment textures are **glued side by side into one image** and the UVs address the pair - sample at `u * 0.5` with REPEAT, never choose a sheet per group (124 groups straddle the boundary) and never normalise into 0..1 (112 groups have u < 0, 268 have v outside 0..1). Models were **mirrored** - M2TW is left-handed, so `uModel` negates X. The two group strings are **type** and **mesh name** and the uint32 is **required/optional**, proven by an IWTE prompt left in a TATR mesh; parts fold by type with the addon's equipment vocabulary. Procedural-HDRI backdrop and lighting, **Randomize variations**, Turntable renamed **Rotate** and off by default. The V axis was already right. `test_viewer3d_http` 22/22 |
| 14 - bug-fix and polish pass | **done** | 14a–14j |
| 14j - replace any picture | done | **v2.0.1.** `unittransfer/images.py` + `web/js/images.js`; `POST /api/image/plan\|replace\|reveal`. Right-click any image anywhere, or the ✎ where a picture is the subject. Resolution mismatch warned (never refused), `.png` → `.tga`, unit cards fanned out to every faction folder, borrowed vanilla art creating the mod's first copy. `test_images` 53/53 |
| 14i - the post-release correction pass | done | repo renamed to `medieval2-gui-toolkit`; Code View Ctrl+Z/Y; folding sidebars; "Open file location" fixed (Explorer arg quoting); ＋ on tier Variant; Abilities folded into **Weapons & abilities**; editable banner format + the ordering screen as a unit list with tier/variant/**classification**; **⇄ Compare city / castle** (`/api/buildings/variants`); **Initial Pool / Replenish Rate / Max Pool** everywhere; two-line recruit rows; building Code View follows field edits; faction sort as a toggle; unit cards on voice rows; ~300 em dashes → 0. Folded into the 2.0.0 release notes, not a new version |
| 14f - EDB unit view, twin compare | done | Requires editable from the unit side, a per-TIER **Twin** column (239 divergences in DaC, 0 in Reforged) with `⇄` to close one, a read-only `pools` code view, the recruitment numbers named, BMDB → **BMDB + Sprites Editor**, Minor Files art. Two shared-machinery bugs fixed. `test_unit_view` 25/25 |
| 14g - the second prose sweep | done | 21 clause-joining dashes → **0**, four documented keeps. 6 of the old 115 hits' causes were defects in `dev/checks/prose_check.py` itself, not in the writing |
| 14e - EDU cleanup and unit tiers | done | `unittransfer/edusort.py` + the `;@m2gt` marker in `edu.py`. Tiers are READ from the mod's own banners (907 of DaC's 916 sit under one). DaC: 15% of the roster moves, and a second run is byte-identical. `test_edusort` 56/56 |
| Release check (14h) | done | `docs/upstream/audit-codebase-2.md`. A BOM cost the EDU and factions parsers their first record SILENTLY (DaC really lost a faction); mixed line endings no longer normalised; cache invalidation derived from `Mod`; the 56 "missing ancillary picture" findings were ours, not the mod's; three suites that could not run, run. **52/52 green.** |
| 14a - loading, switching, Transfer | done | one bug, four masks: the watchdog was killing a live server. Cache out of OneDrive, any request counts as liveness, 224k globs and a per-request folder scan gone, abort + generation on every load, loading bar. `test_liveness_and_cache` 21/21 |
| 14c - launcher, Home, prose | done | launcher exit code 2 + no more guessing, restart-in-place for the console setting, `port_free` asks by binding, Home steps 1 and 3. Its prose item became **14g**, now finished. `test_startup` 48/48 |
| 14d - guided view + Code View | done | seven paired rows, tidy on open without making the dialog dirty, the sticky bug (it was `align-items:start`, not sticky), comment hiding as a hide/show PAIR so nothing is lost, raw lines side by side to 1 px, "Open file location", the dead click on the card, folding headings + an Era group-by. `test_codeview` 141/141 |
| 14b - log and undo/redo | done | log paging (571 ms → 51 ms, 1.1 MB → 29 KB), mode filter, diagnostic button moved in, Ctrl+Z/Ctrl+Y wired for the five editors that never had a scope, and the log now records what the user did beside what the tool did. `test_log_and_activity` 26/26 |

## In-progress detail
Clean. 14a, 14b, 14d and 14e are finished and verified in a running browser;
14c is part-done. Phases 0–13, both passes, 14a, 14b, 14d and 14e are in the
working tree, **not committed or released**.

**The EDU cleanup is the widest single write in the toolkit** - it rewrites
every block of a 35 000-line file - so `edusort.plan` refuses to hand over a
text that is not purely a reordering: same units, same fields, every comment
still present, checked before a byte reaches disk. Measured on both mods: DaC
916 units / 15% moved, Reforged 427 / 39%, both byte-identical on a second run,
no comment lost, and Undo restores the original exactly.

The icon cache lives at `%LOCALAPPDATA%\UnitTransfer\cache\icons` (14a). The old
`.cache/icons/` next to the app is dead weight and can be deleted whenever.

**The Code View's `text` is no longer its bytes.** With comment hiding on,
`cv.text` is the record MINUS its comment-only lines and `cv.base` is the real
thing. Anything that saves must read `base`; four adopters (`traits.js`,
`ancillaries.js`, `factions.js`, `minorfiles.js`) were saving `text` and would
have deleted every comment in the record. Check this on any new adopter.

**Green: 52 of 52 modules, 2156 checks.** The six that used to fail are closed -
one was a real defect of ours (the ancillary image check, see the audit) and the
rest were tests asserting something the code never promised. Detail per suite is
in `docs/upstream/audit-codebase-2.md` §3.

A test no longer hardcodes a mod NAME: `tests/_realmod.pick()` takes the
preferred mod if it is installed, any other installed mod otherwise, and prints
SKIPPED with status 0 when there is none. Three suites used to die on a
`FileNotFoundError` for `Third_Age_6` instead - and a suite that cannot run looks
exactly like one that passes. Still check the installed mod set before blaming a
failure on a regression (memory `unit-transfer-test-mods`).

`/api/log` answers with a page now, not an array: `test_edit_http` and
`test_bmdb_http` were updated for it.

## Read first
- ROADMAP.md - phases, exit criteria, locked decisions.
- `unittransfer/flatrecord.py` - **check here before writing any parser.** Phase 11
  needed no code at all, which is why it exists.
- `unittransfer/buildings.py` - the biggest module and the only one that CREATES a
  record. Everything else in it is a SPLICE of verbatim lines; 7203 of its real
  input lines carry a comment and a re-emitting serialiser loses all of them.
- `unittransfer/edusort.py` - the whole-file EDU cleanup, and the one module that
  decides where a unit BELONGS rather than what it says. Read its docstring
  before changing any grouping rule: every one of them is a measurement over the
  two installed mods, and the obvious rule was wrong in all four cases.
- `unittransfer/vocab.py` - what a drop-down may offer: engine sets hardcoded, and
  everything a mod DEFINES read from the file that defines it, with a `defined`
  map behind the broken-reference warnings. Phase 13 moved banners onto that rule.
- `web/js/core.js` - `MODES` in `wire()`, and `docPoints()`, which every note in
  the UI is written through. One global scope, no build step; adding a module means
  a new file + a `<script>` tag + a MODES entry, all three guarded by
  `tests/test_web_modules.py`.

## Upstream
reference tool reviewed SHA **ac503ac** (2026-09-03), 27 commits and 31 files on
from e6e6982. **The 16a sync is done** and the write-up is the newest entry in
`docs/upstream/SYNC_LOG.md`.

**Nothing in that batch touches 16a.** His three changed `map/` files are
`stratParser.jsx`, `FactionsCampaignTab.jsx` and a new `factionBlockOps.js`, all
of them `descr_strat.txt` faction blocks, which is 16b and 16j; no layer, no
`descr_regions.txt`, no coordinate rule. Ten new files were triaged by hand:
`factionBlockOps.js` is the one worth reading before 16b, because it finds
faction block boundaries with brace-depth tracking so a settlement's own
`region` and `faction_creator` lines are not mistaken for headers, which is
exactly what `campstrat.py`'s interval index has to get right. The other nine
are two faction-clone helpers and a clone dialog (port-concept, compare with
`factionclone.py`), a UTF-16 encoder (audit; ours already writes the BOM, and
his splits astral characters), the New Map Editor's rotated-bbox resampler
(out-of-scope, and OSM besides) and four pieces of cloud and browser-storage
plumbing (skip). The manifest also had five `phases` lists written as numbers
rather than strings, which crashed `sync --accept`; they are strings now.

All 19 of his commits since b4768d5 land in the campaign map editor or the New
Map Editor, so **nothing had to be ported to keep 2.0.0 correct**, and Phase 15
(the 3D model viewer) can start without waiting on anything of his. One
correction came out of it and is applied: `descr_regions`' two bare numbers are
**triumph value then base farming level**, not farming level then unknown -
measured over vanilla's 112 regions, not taken on his word, because both test
mods write 5 and 1 everywhere and cannot tell the two apart. Three facts for
Phase 16 are banked in the manifest's `notes`.

**Phase numbers in the manifest were off by one and are fixed.** It was written
before the 2026-08-18 renumber, so 46 map files said 15 (they are 16) and 10
model/texture files said 14 (they are 15). `upstream_sync.py`'s RULES table is
corrected too, so new files land on the right number.

`docs/upstream/PORT_MANIFEST.json` is authoritative; all 12 phase-13 files carry their
audit verdict in `notes`.

## Open questions for the user
- ~~`OsmBackground.jsx` / `OsmRegionSearch.jsx` - port or drop?~~ **Answered
  2026-09-03: ported, deferred to V3.1**, opt-in and off by default, together
  with `CoastlineTracer`. The generators go to V3.3. The Locked-decisions rule
  that swept them into permanent out-of-scope is amended in ROADMAP.md; the
  three AI assistants are not reclassified.
- `descr_sounds_*.txt` (32 files in DaC) is a real coverage gap this audit
  measured and did not close - the engine's sound scripts, a grammar of its own.
  Its own phase later, or out of scope for V2?

