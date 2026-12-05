# v2.5.2

**Armory Studio reaches past the unit file: generals, leaders and heirs,
mounts and monsters, campaign map models and siege engines. A Reskin mode
makes faction colours without touching the mesh, a copied bow keeps the
bones it moves with, and a big Clean up no longer looks stuck.**

A portable install of v2.4.12 or later fetches this one by itself at the next
start.

Questions, reports and what people are making: [Discord](https://discord.gg/htkpNjk5yq).
The source and every release: [GitHub](https://github.com/ProJ-Yeet/Medieval2-GUI-Toolkit).

![Armory Studio's Characters list](https://github.com/ProJ-Yeet/Medieval2-GUI-Toolkit/releases/download/v2.5.2/armory-characters.png)

![Reskin mode](https://github.com/ProJ-Yeet/Medieval2-GUI-Toolkit/releases/download/v2.5.2/armory-reskin.png)

![Export: a faction's generals, a mount and a strat model](https://github.com/ProJ-Yeet/Medieval2-GUI-Toolkit/releases/download/v2.5.2/armory-export-targets.png)

![Siege engines in the import list](https://github.com/ProJ-Yeet/Medieval2-GUI-Toolkit/releases/download/v2.5.2/armory-siege-engines.png)

![A general's own model in the Unit Editor](https://github.com/ProJ-Yeet/Medieval2-GUI-Toolkit/releases/download/v2.5.2/unit-editor-general-model.png)

## New

* **Armory Studio, models the unit file does not name:**
  * **Characters**: the import list shows what each faction's generals and
    captains wear (`descr_character.txt`) and every leader, heir and named
    character with a model of his own (`descr_strat.txt`). Export can set a
    faction's generals or captains to the new model, beside the one named
    character it could already;
  * **Mounts**: every mount in `descr_mount.txt`, horses to balrogs. Export
    can make a mount ride the new model, or copy one as a new mount;
  * **Siege engines**: every engine's model opens, from the mod or the game's
    packs, with the texture the engine names itself. Export can replace an
    engine's model or copy it as a new engine; its dying and dead models stay;
  * **Strat models**: the model becomes a campaign map `.cas` on the strat
    skeleton, the way the Blender kit builds one, with a `descr_model_strat.txt`
    entry copied from one you pick, and optionally worn by a faction's
    generals or captains. A strat model `.cas` also opens from disk, to be
    changed and built again.
* **Armory Studio: Reskin mode.** Recolour a model the mod has for other
  factions. Look around, move, hide and dye its parts as usual; the mesh is
  read only, and only the recoloured texture is saved, as the ticked factions'
  skin of that model. Leaving the mode puts the project back as it was.
* **Unit Editor:** a general's bodyguard unit shows the model the general
  himself wears, faction by faction, with a button to change it.
* **Clean up:** taking files out of a mod no longer copies each one twice, the
  progress box has a Cancel that works until the mod is touched, and the
  search for unused files is about fifteen times faster.

## Fixed

* **A bow copied onto another archer came apart when he drew.** The export
  kept the body's bones, which had no bow string, and the bow's string half
  went to the hips. The export now keeps the bow's bones, and installs the bow
  the way the chosen skeleton plays one: bending on a `_String` skeleton,
  rigid as in the vanilla game on a plain bow skeleton, and a warning on any
  other.
* **Armory Studio stopped on a saved project** whose part the mod's model no
  longer has (*list index out of range*); that part is left out now.
* **Armory export:** a file name you typed was swapped for the name of the
  folder's only export.
* **Card maker:** a handler unit's war dogs or pigs are drawn beside it, and
  the animals check reads `animal wardogs` as the game does.

## Licence

The toolkit is under the GPLv3. See LICENSE and NOTICE.
