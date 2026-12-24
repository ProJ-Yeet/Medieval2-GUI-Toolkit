"""M2EX's mixed units: a ``soldiers { }`` block in place of the soldier line (132b).

The block names a skeleton model (or none) and a pool of models per armour
level. Until this, such a unit read as having no models at all, so the model
cleaner offered its models for removal and a transfer left them behind.

    python -m tests.test_edu_soldiers
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from unittransfer import bmdb, educeil, edu, unittypical  # noqa: E402

ok = []


def check(label, cond):
    ok.append(bool(cond))
    print(f"  [{'OK ' if cond else 'FAIL'}] {label}")
    return cond


MIX = ("type             Mixed Swords\r\n"
       "dictionary       Mixed_Swords\r\n"
       "category         infantry\r\n"
       "class            heavy\r\n"
       "soldiers         60, 0, 2   ; count, extras, mass\r\n"
       "{\r\n"
       "    skeleton  Sword_A   ; drives the men\r\n"
       "    default\r\n"
       "    {\r\n"
       "        Sword_A\r\n"
       "        Sword_B  sword_c\r\n"
       "        ; Not_A_Model\r\n"
       "    }\r\n"
       "    armour 2 { Sword_D Sword_B }\r\n"
       "}\r\n"
       "attributes       sea_faring, can_withdraw\r\n"
       "formation        1.2, 1.2, 2.4, 2.4, 4, square\r\n"
       "stat_health      1, 0\r\n"
       "stat_pri         9, 3, no, 0, 0, melee, melee_blade, slashing, sword, 25, 1\r\n"
       "ownership        england\r\n\r\n")
PLAIN = ("type             Plain Swords\r\n"
         "dictionary       Plain_Swords\r\n"
         "category         infantry\r\n"
         "class            light\r\n"
         "soldier          Plain_One, 48, 0, 1\r\n"
         "officer          Captain_One\r\n"
         "attributes       sea_faring\r\n"
         "stat_health      1, 0\r\n"
         "armour_ug_levels 0, 1\r\n"
         "armour_ug_models Plain_One, Plain_Two\r\n"
         "ownership        france\r\n")
TEXT = MIX + PLAIN

print("read")
f = edu.parse_text(TEXT)
mix, plain = f.units
check("the file comes back as it was", f.to_text() == TEXT)
check("every model, the comment's name left out",
      mix.model_names() == ["sword_a", "sword_b", "sword_c", "sword_d"])
check("the skeleton line is the soldier model", mix.soldier_model == "Sword_A")
check("a pool per armour level",
      mix.soldier_tiers == [(0, ("Sword_A", "Sword_B", "sword_c")), (2, ("Sword_D", "Sword_B"))])
check("the fields after the block are still read",
      mix.attributes == ["sea_faring", "can_withdraw"] and mix.ownership == ["england"])
check("a plain unit has no pools and the models it had",
      plain.soldier_tiers == [] and plain.model_names() == ["plain_one", "captain_one", "plain_two"])
bare = edu.parse_text(MIX.replace("    skeleton  Sword_A   ; drives the men\r\n", "")).units[0]
check("with no skeleton line the first model stands for it", bare.soldier_model == "Sword_A")
tight = edu.parse_text("type a\nsoldiers 60, 0, 2\n{\ndefault { X\nY }\n}\nownership england\n").units[0]
check("braces on the models' own lines", tight.model_names() == ["x", "y"])
cut = edu.parse_text("type a\nsoldiers 60, 0, 2\n{\ndefault {\nX\ntype b\nsoldier Z, 1, 0, 1\n")
check("a block never closed does not swallow the next unit",
      [u.type for u in cut.units] == ["a", "b"] and cut.units[0].model_names() == ["x"])

print("fields")
labels = dict(edu.block_fields(MIX))
check("the block is one field, its numbers", labels.get("soldiers") == "60, 0, 2")
check("nothing inside it is taken for a field",
      not {"{", "}", "default", "skeleton", "armour", "Sword_A"} & set(labels))
check("its span is the whole block", edu.block_spans(MIX)["soldiers"] == [[5, 15]])
check("labels and spans agree", set(labels) == set(edu.block_spans(MIX)))

print("write")
out = edu.set_field_indexed(MIX, "soldiers", 1, "40, 0, 1")
check("the count changes and the models stay",
      out == MIX.replace("60, 0, 2   ;", "40, 0, 1 ;"))
check("set_field the same", edu.parse_text(edu.set_field(MIX, "soldiers", "40, 0, 1")).units[0].soldier_tiers
      == mix.soldier_tiers)
out = edu.rewrite_block(MIX, model_map={"sword_b": "New_B", "sword_a": "New_A"})
check("a rename reaches every pool and the skeleton",
      edu.parse_text(out).units[0].model_names() == ["new_a", "new_b", "sword_c", "sword_d"]
      and "; Not_A_Model" in out and out.count("New_B") == 2)
check("nothing else moved", out.replace("New_B", "Sword_B").replace("New_A", "Sword_A") == MIX)
out = edu.set_model_slot(MIX, "soldiers#5", "New_D")
check("one place in the block", out == MIX.replace("Sword_D", "New_D"))
out = edu.set_model_slot(MIX, "soldier", "New_A")
check("the soldier model of a mixed unit, with no soldier line added",
      edu.parse_text(out).units[0].soldier_model == "New_A" and "soldier " not in out)
out = edu.add_field(MIX, "officer", "Cap")
check("a new line goes after the block, not into it",
      edu.parse_text(out).units[0].soldier_tiers == mix.soldier_tiers and out.index("officer") > out.rindex("}"))
check("the block goes whole when removed", "Sword_" not in edu.remove_field(MIX, "soldiers")
      and "{" not in edu.remove_field(MIX, "soldiers"))
out = edu.copy_field_group(PLAIN, MIX, "soldier")
check("a base unit's block replaces the soldier line",
      edu.parse_text(out).units[0].soldier_tiers == mix.soldier_tiers and "Plain_One, 48" not in out)
out = edu.copy_field_group(MIX, PLAIN, "soldier")
check("and the other way round", edu.parse_text(out).units[0].soldier_model == "Plain_One" and "{" not in out)
out = edu.apply_base_template(MIX, PLAIN)
check("a base unit's stats leave the block alone",
      edu.parse_text(out).units[0].soldier_tiers == mix.soldier_tiers and "france" in out)

from unittransfer import transfer  # noqa: E402
out = transfer.compose_with_base(PLAIN, MIX, ["soldier"])
check("a unit given a mixed base's men keeps no armour lines of its own",
      "armour_ug" not in out and edu.parse_text(out).units[0].model_names()[0] == "sword_a")

print("who uses a model")
class M:                                                     # noqa: E301
    edu = f
    mounts = {}
    mount_uses = []
real = bmdb._character_models, bmdb._campaign_models
bmdb._character_models = bmdb._campaign_models = lambda mod: []
try:
    users = bmdb.entry_users(M())
finally:
    bmdb._character_models, bmdb._campaign_models = real
check("the model cleaner sees every one of them in use",
      all("Mixed Swords" in users.get(n, {}).get("armour", []) for n in mix.model_names()))
check("and never offers one to be merged away as a soldier line",
      not any(users[n]["soldier"] for n in mix.model_names()))

print("numbers")
check("the men are counted", unittypical.numbers(mix)["men"] == 60)
over = educeil.unit_findings(MIX.replace("60, 0, 2", "140, 0, 2"))
check("and held to the ceiling", [x["value"] for x in over if x["field"] == "soldiers"] == [140])

print(f"\n{sum(ok)}/{len(ok)} checks passed")
sys.exit(0 if all(ok) else 1)
