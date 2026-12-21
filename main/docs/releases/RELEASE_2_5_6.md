# v2.5.6

**The building editor copies art and text between cultures and mods and
deletes buildings, mounts come in the skin of the faction you ask for, and a
faction brought with Add a Faction arrives whole: its captains, horses,
banners and shields.**

A portable install of v2.4.12 or later fetches this one by itself at the next
start.

Questions, reports and what people are making: [Discord](https://discord.gg/htkpNjk5yq).
The source and every release: [GitHub](https://github.com/ProJ-Yeet/Medieval2-GUI-Toolkit).

## New

* **Building editor, five things asked for on Discord.** *Delete building…*
  takes a whole building line out, and refuses while the campaign start,
  scripts or other buildings still name it, listing where. *Use art from…*
  takes a picture from this mod, another mod or the base game, packed art
  included, or another building's. *Fit to this mod's card size* scales and
  crops a picture to the size the game expects, and *Add the game's frame*
  puts the vanilla frame on the big one. *Copy art to other cultures…* copies
  a building's pictures into the cultures you tick, and *Copy this text to…*
  copies its name and descriptions to another culture, the shared entry or
  all of them.
* **Mounts in the faction you ask for.** The model galleries (the Models
  editor's, and Unit Transfer's Model entries and Mounts views) have a faction
  list, and a model with no skin for that faction says so on its tile. A
  transfer gives every faction that rides the mount a skin of its own (taken
  from a mount drawn on the same sheets, else the mercenaries'), since the
  game draws nothing for an owner the mount has no skin for. The plan says
  which, and the dialog's *Mount skin* section changes the pick.
* **Add a Faction brings the faction's own shields.** A faction brought from
  another mod, such as Novgorod from the Teutonic campaign, now gets its own
  shield on the end-turn scroll, the faction summary and the faction lists,
  even when this mod uses the base game's icon sheets. The Factions editor
  warns when a shield name is not in the sheets the game reads.

## Fixed

* **Add a Faction: invisible captains and riderless horses.** A brought
  faction's officers, horses and generals now get a texture for it, as its
  soldiers already did. Without one the game draws the model invisible.
* **Add a Faction: the faction flew its stand-in's banners.** Its banner rows
  now name the banner art brought for it, also where the stand-in's banners
  are named after another slot (SSHIM's cumans fly the old aztecs art).
* **Add a Faction: the new faction showed its code name** in a mod with no
  `text/expanded.txt` of its own. Its shown name and event texts now come
  across, read out of a Kingdoms campaign's packs where that is where they are.
* **Card maker: horse armour that did not match the game.** When several
  factions share a rider's texture (SSHIM's Heavy Boyars: hungary, poland and
  kievan_rus), the horse under him took the first faction's armour. It now
  takes the armour of the unit's owner, as the game does. The 3D viewer's
  mount does the same.
* **A modeldb with blank space after a skeleton name could not be read**
  (`19 MTW2_HR_Sword_Slash 2` with spaces after it). The game takes that as
  an empty name, and now so does the toolkit.

## Licence

The toolkit is under the GPLv3. See LICENSE and NOTICE.
