# v2.6.0

**Rome: Total War joins in, the toolkit gets a window of its own, any shield
unit can form a testudo, and animations can be posed by hand.** The biggest
release since 2.5.0, with much of it asked for on Discord.

**What to download:** `Medieval2-GUI-Toolkit-v2.6.0.zip` is the toolkit as
always. `M2-GUI-Kit-Setup-v2.6.0-experimental.exe` is the new installer, see
*A window of its own* below. You need only one of them.

A portable install of v2.4.12 or later fetches this one by itself at the next
start.

Questions, reports and what people are making: [Discord](https://discord.gg/htkpNjk5yq).

## Rome: Total War

Give the toolkit Rome's folder on the Home page, and Rome, Barbarian Invasion
and their mods are in your mod list.

![Units carried across, in battles in both games](https://raw.githubusercontent.com/ProJ-Yeet/Medieval2-GUI-Toolkit/v2.6.0/main/web/whatsnew/img/2.6.0/rome-units.jpg)

* **Units go both ways.** Take a Roman unit into a Medieval II mod, or a
  Medieval II unit into a Rome mod, with riders, elephants and siege engines.
  They fight on the other game's moves or keep their own animations.
* **Rome's mods are edited like any other**: units, bulk stats, buildings,
  traits, ancillaries, factions, texts and regions. Make a mod from Home
  first; the game's own folders are never written to.

## A window of its own - experimental

The new installer puts the toolkit in a window of its own, with an icon in the
Start menu. No browser tab and no .bat file. It updates itself like the zip
does.

* **This is an experiment. If anything is wrong with it, please tell us**, with
  the Report button in the toolkit or on Discord.
* Windows may say *Windows protected your PC*, because the installer is new and
  not signed. *More info*, then *Run anyway*, starts it.
* It starts with fresh settings in `M2 GUI-Kit` in your user folder. What you
  changed with a copy from the zip is undone in that copy.
* The zip stays as it is, and nobody has to switch.

## Testudo - beta

Give almost any infantry unit with a shield a wall of shields in front and a
roof behind. Pick units by their cards, choose 2 or 3 ranks, look at them in
formation, and press Install. One Undo takes it back.

![How to give a unit the testudo on M2TWEOP, step by step](https://raw.githubusercontent.com/ProJ-Yeet/Medieval2-GUI-Toolkit/v2.6.0/main/web/whatsnew/img/2.6.0/testudo-guide.jpg)

![The Citadel Guard forms up, turns its side shields out and marches](https://raw.githubusercontent.com/ProJ-Yeet/Medieval2-GUI-Toolkit/v2.6.0/main/web/whatsnew/img/2.6.0/testudo.webp)

* **On M2TWEOP** it is an ability of its own that the AI uses too. You choose
  whether the unit counts as a Spear Wall or a Shield Wall while formed. Or let
  it take the place of one of the two.
* **On M2EX, please wait a little.** There the testudo becomes a part of the
  engine itself. The change is with Panno, who makes M2EX, as a pull request;
  the first M2EX version that has it is the one to use. After that the
  attributes `testudo2`, `testudo3` and `testudoside` in the unit file are all
  it takes, side shields included.
* **In plain Medieval II** it takes the place of Spear Wall.

![Three ranks on the march in M2EX](https://raw.githubusercontent.com/ProJ-Yeet/Medieval2-GUI-Toolkit/v2.6.0/main/web/whatsnew/img/2.6.0/testudo-battle.jpg)

**Found a bug with the testudo? Please post it**, in the bugs forum on
[Discord](https://discord.gg/htkpNjk5yq) or with the Report button in the
toolkit. Say which mod and unit it was, and what the unit did.

## Keyframe editor and Swap animations - beta

Pose a man, a rider, a mount or a weapon by hand, and the frames between your
keys are filled in. Speed curves, both hands on a weapon, one bone linked to
another, and a weapon hidden for a while are all keys on one timeline.

![The keyframe editor, with speed curves under the timeline](https://raw.githubusercontent.com/ProJ-Yeet/Medieval2-GUI-Toolkit/v2.6.0/main/web/whatsnew/img/2.6.0/keyframe-editor.jpg)

*Swap* puts another skeleton's animation into a slot, with both played side by
side first and a note of what the game needs kept.

![Swap: two animations side by side](https://raw.githubusercontent.com/ProJ-Yeet/Medieval2-GUI-Toolkit/v2.6.0/main/web/whatsnew/img/2.6.0/swap-animations.jpg)

*Beta features are shown after ticking* Opt into beta features *at the top of
Settings. They are finished enough to use, and we want to hear how they do.*

## Also new

* **What's new**: these notes open once after an update, with every older release in
  the list beside them. Click the version at the top to see them again.

![What's new, with every release in the list](https://raw.githubusercontent.com/ProJ-Yeet/Medieval2-GUI-Toolkit/v2.6.0/main/web/whatsnew/img/2.6.0/whats-new.jpg)

* **Mount editor**: everything in `descr_mount.txt`, with the riders' seats as
  dots you drag on the model.

![An elephant's seats, moved on the model](https://raw.githubusercontent.com/ProJ-Yeet/Medieval2-GUI-Toolkit/v2.6.0/main/web/whatsnew/img/2.6.0/mounts.jpg)

* **Weapon swap** in Armory Studio: give a unit the weapon of another, from any
  mod, with its art, its numbers and its sound. As a new unit or in place.
* **Packed files.** See what is inside the game's and a mod's `.pack` archives
  and unpack it into your mod. And what a mod leaves to the game is fetched by
  the toolkit itself: nothing asks you to unpack any more.
* **Battle settlements.** Give a faction another culture's towns and castles on
  the battle map. *Widen battle settlements* (beta) makes them up to 1.6 times
  wider for large units.
* **Boiling oil** for mods that have none: the gates of stone towns and castles
  pour it on whoever stands there, as in the Kingdoms campaigns. Open *Walls and
  towers* and click *Boiling oil…*.
* **Find and change many units at once.** Filters for attributes, weapon
  attributes and formations, and bulk changes to charge distance, attributes,
  formation, discipline and training.
* **Unit library.** Keep a mod's units with everything they need, and delete the
  mod. They stay ready to transfer.
* **Building editor**: type a line's own name, add a tier or take one out, and see
  which bonuses a level only displays.
* **Home** finds out whether a mod runs on M2TWEOP, M2EX or both, shows its logo,
  and keeps the jobs of now and then under *Tools*.

## Units and factions

* All armour levels or officers of a unit side by side, on foot or mounted.
* *Same look* finds units that share a model or a body.
* Mark changes on units now and apply them together later.
* *Stats from tags* in Unit Sheets works out what armour, training and class are
  worth in your mod, and suggests numbers for every unit.
* A new faction's starting armies can be changed to its own units.
* Every list of units shows all of them; long ones used to stop at 120 to 400.
* Copying, bringing or renaming a faction takes all its pictures along.

## Campaign map

* Carve a new province out of others, smooth the coast you are looking at, and
  give land a town cannot reach to one that can.
* One mercenary pool for each province, out of a shared one.
* *Typical for its size* fills a settlement with the buildings others like it have.
* The two radar pictures drawn from the map.
* The map check names land bridges the game leaves out, gives stray colours back
  to their province, and moves a resource in the sea to the nearest land.

## For M2EX mods

* Five add-ons, put in and taken out with one click: army sort, upcoming events,
  a recruitment filter, recruiting for forts, and unit upgrades.
* Units with several models, and M2EX's own unit lines, in the Unit Editor.
* Fort lines, governor and leader conditions, price multipliers, 16-bit heights
  and `.sd.xml` interface sheets.
* PBR maps out of Armory Studio's bake.

## Models and animations

* A pivot and a hinge of your own in Armory Studio, and your own texture names and
  folders on install.
* Light Bake takes objects that draw on two sheets.
* Animation editor: bones shown, one part of an action at its own speed, and one
  action joined to another with a blend.

## Fixed

* **"Relentless, no blocking" kits closed the original game** in the first fight.
  Kits made since 2.5.0 are put right by themselves.
* **Add a Faction**: captains and campaign armies that were invisible, and banners
  and shields that were the wrong ones.
* **A `battle_models.modeldb` that counts more models than it holds** is put right
  as it is read. For any other fault, *Show me the place* opens the file where
  reading stopped.
* Setting, trimming or changing the speed of a loose animation no longer stops the
  3D view, and a blank 3D view says why.
* A building's small picture goes where the game looks for it before it is built.
* Undo refuses when its backup is gone, names the file, and touches nothing.
* A save waits a moment for a file a virus scanner holds, instead of failing.
* Missing trait and ancillary texts are found by Health and added with one button.
* Every window fits from a small laptop to a 4K screen, and works from the keyboard.
