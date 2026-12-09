# v2.5.3

**The Models editor gets an Animations tab, the Unit Editor changes the stats
of many units at once, Unit Transfer brings model entries and mounts on their
own, and Armory Studio keeps a model's faction skins and makes flagbearers.**

A portable install of v2.4.12 or later fetches this one by itself at the next
start.

Questions, reports and what people are making: [Discord](https://discord.gg/htkpNjk5yq).
The source and every release: [GitHub](https://github.com/ProJ-Yeet/Medieval2-GUI-Toolkit).

![The Animations tab](https://github.com/ProJ-Yeet/Medieval2-GUI-Toolkit/releases/download/v2.5.3/animations-tab.png)

![Bulk stats](https://github.com/ProJ-Yeet/Medieval2-GUI-Toolkit/releases/download/v2.5.3/bulk-stats.png)

![Unit Transfer's Mounts view](https://github.com/ProJ-Yeet/Medieval2-GUI-Toolkit/releases/download/v2.5.3/transfer-mounts.png)

![Armory Studio: a sheet per faction skin](https://github.com/ProJ-Yeet/Medieval2-GUI-Toolkit/releases/download/v2.5.3/armory-faction-skins.png)

## New

* **Models editor: an Animations tab.** Every skeleton the mod's entries play,
  the most used first, with a filter. Pick one and it plays on the entry most
  units wear, with the viewer's Animations panel beside it: edit an action,
  scale the skeleton, load an `.ms3d` or build a kit from there.
* **Unit Editor: Bulk stats.** In select mode, tick units and change one or
  more stats on all of them: set, add, multiply or change by a percent, the
  same stats as Unit Sheets. A preview shows every unit's before and after;
  Write puts it in the unit file as one Log entry you can undo.
* **Unit Transfer: Model entries and Mounts.** A switch in the header shows the
  source mod's model entries or mounts as 3D tiles. Pick some and Import brings
  just those across, with their files and animations, and no unit. A fifth
  choice under *What this transfer creates*, **Mount only**, brings a unit's
  mount and nothing else.
* **Armory Studio, faction skins:** a part that comes in several faction skins
  (a flag, a shield) keeps them when the model goes into a mod. One mesh, one
  entry, and a sheet per skin, each faction pointed at its own; or one skin for
  every faction. Each sheet can take a file name of its own, and it works onto
  mounts and characters too.
* **Armory Studio: Make flagbearer** rigs the selected flag and the left arm the
  way the game's own flag officers are, and *Into a mod* puts the model in the
  unit's flag officer slot.
* **Armory Studio:** a model whose parts wear two or fewer sheets keeps its own
  textures instead of baking new ones (*Bake textures anyway* in the UV menu
  if you want them), a mount's parts can spill onto the attachment sheet when
  the main one is full, and Detailed mode has *Flip faces* and a Face
  orientation view.
* **Kitbash:** two *relentless* presets clear the knockback actions (and with
  the second, the blocking reactions too), and *Clear a group* clears every
  action whose name holds the text typed.
* **Animation editor:** saving a changed action can point every line that plays
  that file, on this skeleton or every skeleton, not just the one action. A
  mod with `no_animdb = 1` in its `.cfg` is read as such, so the editor says
  that a loose file is what plays.

## Fixed

* **Every transfer that ported animations failed on a Turkish Windows**
  (*'NoneType' object has no attribute 'splitlines'*).
* **A scaled skeleton kept a man's size.** Animation Scale moved only the
  pelvis; the skeleton's bones are scaled now, as the mod's own troll
  skeletons are. Kits made before this need making again.
* **Armory parts took a neighbour's geometry** after the source file was saved
  again in another order: a sword that was a helmet, a horn that was a pair of
  legs. A part now finds its own group again, or is left out with a warning.
* **Armory *Into a mod*** said *bake the model first* for a model whose name has
  a space in it, and a refusal (such as adding a new horse) never showed its
  reason.
* **Replacing one unit model replaced every unit model**: a model opened from
  an entry kept that entry's name, so Overwrite rewrote the entry every unit
  wears. The default name is a new one now.
* **Campaign Map:** a campaign that ships its own map can be painted.
* Dropping a `.glb` or `.dae` animation with *Opt into beta features* off now
  says it needs that toggle.

## Licence

The toolkit is under the GPLv3. See LICENSE and NOTICE.
