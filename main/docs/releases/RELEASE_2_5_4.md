# v2.5.4

**The card maker poses horses and elephants, Armory fits a man's actions to
a troll or a dwarf, and Unit Transfer brings a siege tower's whole volley:
the bolt, what it bursts into, and the models and textures they need.**

A portable install of v2.4.12 or later fetches this one by itself at the next
start.

Questions, reports and what people are making: [Discord](https://discord.gg/htkpNjk5yq).
The source and every release: [GitHub](https://github.com/ProJ-Yeet/Medieval2-GUI-Toolkit).

![The card maker's mount rig](https://github.com/ProJ-Yeet/Medieval2-GUI-Toolkit/releases/download/v2.5.4/card-maker-mount-rig.png)

![The Animations tab on the base game](https://github.com/ProJ-Yeet/Medieval2-GUI-Toolkit/releases/download/v2.5.4/animations-tab-base-game.png)

## New

* **Card maker: a rig for the mount.** A horse or an elephant under the rider
  gets IK controllers of its own, built from the mount's skeleton, with a few
  starter poses to pick from.
* **Armory Studio fits a man's actions to the model's own skeleton.** A troll,
  a dwarf or a goblin plays a man's walk with its own proportions: each limb is
  aimed where the source's points, and the root rides at the model's leg
  height. The Troll, Dwarf and Goblin body presets are now shapes taken from
  Divide and Conquer's own skeletons, not plain scales.
* **Animations: a mod on the base game's packs can get its own.** *Give this
  mod its own animation packs* copies the four pack files in (about 54 MB), so
  its actions can be edited and saved. One Undo takes them out.
* **The Animations tab picks its own mod**, the base game included, and says
  whether the base game is open to edits.
* **Add a Faction from a Kingdoms campaign** reads the faction's art and names
  out of the campaign's own packs and gives every shared model a skin for the
  new faction, so its units are no longer invisible.
* **Ancillaries:** a stock picture a mod does not ship is looked up in the
  game's packs and shown, no unpacking needed.
* **Health and Armory install warn about very long texture paths** in the
  modeldb. A path of 127 characters or more crashes a battle as it loads; 121
  to 126 is untried and gets a warning.

## Fixed

* **Siege towers and other weapons whose shot bursts in the air fired shots
  that never landed** after a transfer. A projectile now brings the area
  effects it bursts into and the projectiles they fire, and its own models and
  their textures, pointed at the new mod.
* **Transfer's Apply said "Something went wrong"** after a transfer that had
  in fact worked. A typed dictionary or unit name now carries through the
  whole transfer too.
* **The Transfer screen flagged a siege engine or projectile as "not defined"**
  in the destination, though the transfer brings it.
* **A horse animation whose position block starts after a gap** would not
  read.
* **Armory:** Rename with an apostrophe, and a generals target already wearing
  the model, no longer block the write. A bow baked from a `.glb` keeps its
  string and left hand.
* **Armory Studio and the card maker drew nothing** in a browser with WebGL off
  (some Firefox privacy setups). They now say so, and how to turn it on.

## Licence

The toolkit is under the GPLv3. See LICENSE and NOTICE.
