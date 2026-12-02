"""A skeleton name keeps the case it was typed in (user report, 2026-12-02).

The game looks a skeleton up by its exact name: an entry pointing at
``mtw2_fast_spearman`` when the pack holds ``MTW2_Fast_Spearman`` shows up as
a missing skeleton and crashes the battle. The Models editor used to lower-case
every name it was sent, and the writer treated a case-only change as no change,
so retyping the right case never reached the file.

  A. the edit request keeps the skeletons' case (the mount type is lowered)
  B. modeldb.rewrite_animations writes a case-only change
  C. re-writing an entry's own records is still a no-op
  D. the edit plan writes the case typed, and the file parses back with it

Read-only on the real mod: the rewritten entry is parsed in memory.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from unittransfer import modeldb, edit
from unittransfer.mod import Mod
from tests._realmod import pick

ok = []
def check(label, cond):
    ok.append(bool(cond)); print(f"  [{'OK ' if cond else 'FAIL'}] {label}")


print("=== A: the request ===")
req = edit.request_from_dict({"unit": "x", "model_edits": [{"entry": "x", "animations": [
    {"mount_type": "Horse", "primary": " MTW2_Fast_Spearman ", "secondary": "fs_Horse"}]}]})
anims = req.model_edits[0].animations
check("primary and secondary keep their case",
      anims[0]["primary"] == "MTW2_Fast_Spearman" and anims[0]["secondary"] == "fs_Horse")
check("the mount type is lower-cased", anims[0]["mount_type"] == "horse")

DST = pick("Divide_and_Conquer_EUR", "Divide_and_Conquer", need="unit_models/battle_models.modeldb")
mod = Mod(DST)
db = modeldb.parse_file(DST / "data" / "unit_models" / "battle_models.modeldb")
soldiers = {(u.soldier_model or "").lower(): u.type for u in mod.edu.units}
e = next(x for x in db.entries if x.name.lower() in soldiers and x.animations
         and any(c.isupper() for c in x.animations[0].primary_skeleton))
old = e.animations[0].primary_skeleton
flipped = old.swapcase()
print(f"\n=== B/C: rewrite_animations on '{e.name}' ({old} -> {flipped}) ===")
new = [modeldb.Animation(a.mount_type, a.primary_skeleton, a.secondary_skeleton, [], [])
       for a in e.animations]
new[0] = modeldb.Animation(new[0].mount_type, flipped, new[0].secondary_skeleton, [], [])
check("a case-only change is written",
      modeldb.rewrite_animations(e.raw, new, pad=e.first_entry_pad) != e.raw)
check("re-writing the entry's own records is a no-op",
      modeldb.rewrite_animations(e.raw, e.animations, pad=e.first_entry_pad) == e.raw)
check("a mount type that only differs in case is left alone",
      modeldb.rewrite_animations(e.raw, [modeldb.Animation(a.mount_type.upper(), a.primary_skeleton,
                                                          a.secondary_skeleton, [], [])
                                         for a in e.animations], pad=e.first_entry_pad) == e.raw)

print("\n=== D: the edit plan ===")
body = [{"mount_type": a.mount_type, "primary": a.primary_skeleton, "secondary": a.secondary_skeleton}
        for a in e.animations]
body[0]["primary"] = flipped
plan = edit.plan_edit(mod, edit.request_from_dict(
    {"unit": soldiers[e.name.lower()], "model_edits": [{"entry": e.name, "animations": body}]}))
new_raw = plan.entry_updates.get(e.name) or plan.entry_updates.get(e.name.lower())
check("the plan rewrites the entry", bool(new_raw))
got = None
if new_raw:
    i = next(k for k, x in enumerate(db.entries) if x.name == e.name)
    keep = db.entries[i]
    db.entries[i] = modeldb.ModelEntry(
        name=keep.name, scale=keep.scale, lods=keep.lods, main_textures=keep.main_textures,
        attach_textures=keep.attach_textures, animations=keep.animations,
        torch_index=keep.torch_index, torch=keep.torch, raw=new_raw,
        first_entry_pad=keep.first_entry_pad)
    got = modeldb.parse_text(db.to_text()).get(e.name)
check("the entry reads back with the case typed",
      got is not None and got.animations[0].primary_skeleton == flipped)
check("the change is listed", any(flipped in c for c in plan.changes))
from unittransfer import animpack
packs, _w = animpack.packs_for(mod.data)
if packs is not None and packs.skels is not None and \
        any(x.name == old for x in packs.skels.entries):
    check("a name the pack spells otherwise is warned about",
          any(flipped in w and old in w for w in plan.warnings))
else:
    print("  (no pack spelling to compare against: case warning not checked)")

print(f"\n{sum(ok)}/{len(ok)} checks passed")
sys.exit(0 if all(ok) else 1)
