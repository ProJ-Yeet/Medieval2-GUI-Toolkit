# v2.5.1

**The card maker makes many cards at once, a texture converter, Unit Sheets
on a screen of their own, and a long list of fixes and wishes from players.**
Five heavier tools ship behind *Opt into beta features* in Settings while
they are tried in the game.

A portable install of v2.4.12 or later fetches this one by itself at the next
start.

Questions, reports and what people are making: [Discord](https://discord.gg/htkpNjk5yq).
The source and every release: [GitHub](https://github.com/ProJ-Yeet/Medieval2-GUI-Toolkit).

![The card maker's presets and Make cards](https://github.com/ProJ-Yeet/Medieval2-GUI-Toolkit/releases/download/v2.5.1/card-presets.png)

![The texture converter](https://github.com/ProJ-Yeet/Medieval2-GUI-Toolkit/releases/download/v2.5.1/texture-converter.png)

![Unit Sheets on a screen of their own](https://github.com/ProJ-Yeet/Medieval2-GUI-Toolkit/releases/download/v2.5.1/unit-sheets.png)

## New

* **Unit card maker:**
  * **presets**: a card's camera, lights, pose and finish saved for one or
    more skeletons, and optionally a culture or faction. A skeleton can have
    several, and *Random* picks among them;
  * **Make cards** for a faction, a culture, every unit or the ones picked,
    with one preset or each unit's best fit, with progress and Stop;
  * a **gallery** of every unit with a card; a click opens it for edits;
  * IK shoulder controllers, and Blender's rotation rings on the selected bone.
* **Models Editor: Texture converter.** A folder of PNG, TGA, JPG, BMP or DDS
  pictures to `.texture`, or `.texture` back to PNG, TGA or DDS, beside the
  sources or into a folder of your choice. A source is never written over.
* **Unit Sheets have a screen of their own** on the menu, full width. The
  Unit Editor's and Buildings' button still opens them as a dialog.
* **Models Editor: Normals** on each model entry makes its normal maps again
  from its colour sheets, planned and confirmed first; the Log undoes it.
* **Model viewer: Hide at rest.** A weapon hidden while the man stands idle
  and shown when he fights, charges or braces.
* **Animation editor: Cut out keys a to b** takes a stretch out of the middle
  of an animation.
* **Armory Studio:** Ctrl+Z and Ctrl+Y step an animation scale change, with a
  Reset button, and the export's Body scale takes a custom X / Y / Z.
* **Buildings:** copy several recruit pools at once and paste them into
  another building's tier, skipping units it already trains; the upgrade
  path folds away.
* **Unit Editor:** the Recruitment tab's *Remove all* / *Keep all*; a card
  shown big from its slot; *Create in the card maker...* from the card
  dialog.
* **Unit Sounds:** a donor unit's voice plays when you pick it to copy from.
* **Transfer:** the Factions table folds, and the faction picks are
  remembered for each pair of mods, with *Forget them*.
* **The unit picker's faction filter** shows each faction's name with its code.
* **Behind *Opt into beta features*** (Settings), to be tried in the game
  first: the Clean up dialog's *Organise into folders* and *Identical
  textures*, the card gallery's *Into the mod*, and loading `.glb` and `.dae` animations (`.ms3d` stays open to everyone).

## Fixed

* **A skeleton name typed in capitals was saved in small letters**, and the
  game crashed on the missing skeleton. The case typed is kept now, and
  Probe warns when the pack spells it otherwise. A transfer adds such a
  skeleton under the pack's own spelling.
* **The file buttons were drawn by the browser**, in the browser's language;
  every one is the toolkit's own button now.
* **The 3D stage's height was saved as the side panel's width.**
* **Armory's export folder list** no longer offers textures and unit_sprites
  folders.

## Licence

The toolkit is under the GPLv3. See LICENSE and NOTICE.
