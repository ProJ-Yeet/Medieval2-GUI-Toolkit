# v2.5.5

**Riders sit on their horses in the card maker again, the unit editor's 3D
preview wears the skin of the faction you opened the unit from, and its full
screen fills the screen.**

A portable install of v2.4.12 or later fetches this one by itself at the next
start.

Questions, reports and what people are making: [Discord](https://discord.gg/htkpNjk5yq).
The source and every release: [GitHub](https://github.com/ProJ-Yeet/Medieval2-GUI-Toolkit).

## New

* **The unit editor's 3D preview opens in the viewing faction's skin.** Open
  Gondor infantry from Gondor's group and it wears Gondor's texture; open it
  from another owner and it wears theirs. With the list not grouped by
  faction, a faction ticked in the sidebar that owns the unit is used, then
  its owners in order.

## Fixed

* **Most horses in S.S. 6.4 (SSHIP) had their rider sitting behind the saddle**
  in the card maker. 28 of the 36 animation files of its main horse say their
  positions are stored further on than they are, and the toolkit refused them,
  so no horse action loaded and the rider was never seated. All 36 now read,
  and if a horse's action still will not load, the card maker seats the rider
  using another of the horse's actions.
* **Full screen in the unit editor's 3D preview** (and the model browser's):
  the controls no longer start under the model and creep off to the right,
  and the drag bar under the model is gone. The model fills the screen with
  the controls beside it at full height.

## Licence

The toolkit is under the GPLv3. See LICENSE and NOTICE.
