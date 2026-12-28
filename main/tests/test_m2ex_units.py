"""Phase 143d: M2EX's own unit lines, made, moved and taken off.

    python -m tests.test_m2ex_units

The game reads a unit's lines in one fixed order, so every new line is checked
for where it lands, not only for being there. A `soldiers { }` block takes the
place of the soldier line AND of the four armour_ug lines: the game goes from
the block straight to `ownership`.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tests import _minimod, _tmp
from unittransfer import config, edit, edu, modflags, transfer
from unittransfer.mod import Mod

ok = []


def check(label, cond):
    ok.append(bool(cond))
    print(f"  [{'OK ' if cond else 'FAIL'}] {label}")


cfg = Path(_tmp.mkdtemp(prefix="ut_cfg_"))
config.CONFIG_DIR = cfg
config.BACKUP_DIR = cfg / "backups"
config.SETTINGS_PATH = cfg / "settings.json"
config.LOG_PATH = cfg / "transfers.json"
config._cache_dir = cfg / "cache"

UNIT = """type             Knights
dictionary       Knights      ; the lot
category         cavalry
class            heavy
voice_type       Heavy
soldier          knight, 40, 0, 1.2, 0.4      ; big men
officer          knight_captain
mount            pony
attributes       sea_faring, can_withdraw
formation        2, 4, 4, 6, 3, square
stat_health      1, 0
stat_pri         9, 3, no, 0, 0, melee, melee_blade, slashing, sword, 25, 1
stat_pri_attr    no
stat_mental      9, disciplined, trained
stat_charge_dist 45
stat_fire_delay  0
stat_cost        1, 500, 200, 80, 60, 500, 4, 100
armour_ug_levels 3, 4
armour_ug_models knight, knight_ug1
ownership        england, france
era 0            england
"""


def keys(block):
    return [edu.line_key(ln) for ln in edu.field_lines(block) if edu.line_key(ln)]


def in_order(block):
    at = [edu.CANONICAL_ORDER.index(k) for k in keys(block) if k in edu.CANONICAL_ORDER]
    return at == sorted(at)


# ---- 1) where each line goes ------------------------------------------------------
print("\n1) where each line goes")
VALUES = {"dismount_skeleton": "fs_a, fs_b", "dismount_model": "foot_knight", "dismount_as": "Spearmen",
          "dismount_attack": "9, 2", "dismount_attack_sec": "7, 1", "dismount_armour": "5, 4, 3",
          "dismount_health": "1", "dismount_morale": "7", "dismount_speed": "1.1",
          "dismount_stat_pri": "9, 3, no, 0, 0, melee, melee_blade, slashing, sword, 25, 1",
          "dismount_stat_pri_attr": "no",
          "dismount_stat_sec": "5, 1, no, 0, 0, melee, melee_blade, slashing, sword, 25, 1",
          "dismount_stat_sec_attr": "no", "testudo_spacing": "0.87, 0.62", "mount_health": "2", "mount_armour": "3, 1",
          "mount_speed": "1.2", "mount_charge": "4", "spacing_factor": "0.8",
          "status_spacing": "1, 1, 1, 1, 1, 1, 1, 1", "fatigue_spacing": "1, 1, 1.05, 1.1, 1.15, 1.15",
          "morale_spacing": "0.7, 0.8, 0.9, 1, 1.1, 1.25, 1.35",
          "armour_ug_info": "Knights_info, Knights_ug1_info", "armour_ug_card": "Knights, Knights_ug1"}
check("every one of M2EX's lines is known", set(VALUES) == set(edu.M2EX_KEYS))
full = edu.apply_field_edits(UNIT, dict(reversed(list(VALUES.items()))))
k = keys(full)
check("added in any order they land in the game's", in_order(full))
check("the dismount lines are between the attributes and the formation",
      k.index("attributes") < min(k.index(x) for x in VALUES if "mount_" in x)
      and max(k.index(x) for x in VALUES if "mount_" in x) < k.index("formation"))
check("a weapon's attributes are the line under it",
      k[k.index("dismount_stat_pri") + 1] == "dismount_stat_pri_attr"
      and k[k.index("dismount_stat_sec") + 1] == "dismount_stat_sec_attr")
check("the spacing lines are right after stat_mental, in order",
      k[k.index("stat_mental") + 1:k.index("stat_charge_dist")]
      == ["spacing_factor", "status_spacing", "fatigue_spacing", "morale_spacing"])
check("the pictures by armour are under the models, the info card first",
      k[k.index("armour_ug_models") + 1:k.index("ownership")] == ["armour_ug_info", "armour_ug_card"])
u = edu.parse_text(full).units[0]
check("they are read back", u.armour_ug_card == ["Knights", "Knights_ug1"]
      and u.dismount_model == "foot_knight" and u.dismount_as == "Spearmen")
check("the model of the man on foot is one of the unit's", "foot_knight" in u.model_names())
check("and follows a rename", "foot_x" in edu.parse_text(edu.rewrite_block(
    full, model_map={"foot_knight": "foot_x"})).units[0].model_names())
check("a testudo's distances are right under the formation's", k[k.index("formation") + 1] == "testudo_spacing")
check("offered on M2EX and not on the original game, but for the one line not every M2EX reads",
      set(VALUES) - {"testudo_spacing"} == set(VALUES) & set(edu.known_fields(True)) and not set(VALUES) & set(edu.known_fields(False))
      and "soldiers" not in edu.known_fields(True))

# ---- 2) several models ----------------------------------------------------------------
print("\n2) several models in a unit")
TIERS = [(4, ["knight_ug1"]), (3, ["knight", "knight_b", "knight_c"])]
mixed = edu.set_soldier_pools(UNIT, "knight", TIERS)
u = edu.parse_text(mixed).units[0]
check("the block reads back, its levels in order",
      u.soldier_model == "knight" and u.soldier_tiers == [(3, ("knight", "knight_b", "knight_c")), (4, ("knight_ug1",))])
check("the men, extras, mass and radius are the soldier line's",
      dict(edu.block_fields(mixed))["soldiers"] == "40, 0, 1.2, 0.4" and "; big men" in mixed)
check("the soldier line and the armour lines are gone",
      not {"soldier", "armour_ug_levels", "armour_ug_models"} & set(keys(mixed)))
check("nothing else moved",
      [ln for ln in UNIT.splitlines() if not ln.startswith(("soldier", "armour_ug"))]
      == [ln for ln in edu.remove_field(mixed, "soldiers").splitlines()])
check("each brace is alone on its line, as the game wants it", [ln.strip() for ln in mixed.splitlines()
      if "{" in ln or "}" in ln] == ["{", "{", "}", "{", "}", "}"])
again = edu.set_soldier_pools(mixed, "", [(0, ["knight", "knight_b"])])
check("changed again, with no skeleton of its own: each man moves by his own model's",
      "skeleton" not in again and "default" in again
      and edu.parse_text(again).units[0].soldier_tiers == [(0, ("knight", "knight_b"))])
back = edu.one_soldier_model(mixed)
check("and back to one model a level: the unit it was", edu.parse_text(back).units[0].armour_ug_models
      == ["knight", "knight_ug1"] and dict(edu.block_fields(back))["armour_ug_levels"] == "3, 4"
      and dict(edu.block_fields(back))["soldier"] == "knight, 40, 0, 1.2, 0.4" and in_order(back))

# ---- 3) a mod that is not M2EX ---------------------------------------------------------
print("\n3) taken to the original game")
plain, gone = edu.without_m2ex(full)
check("every line it would stop at is off, the rest as it was", plain == UNIT and set(gone) == set(VALUES))
plain, gone = edu.without_m2ex(mixed)
check("a mixed unit gets a soldier line and its armour models", "soldiers" in gone
      and edu.parse_text(plain).units[0].armour_ug_models == ["knight", "knight_ug1"])
check("a unit with none of it is left alone", edu.without_m2ex(UNIT) == (UNIT, []))



def make(name, m2ex, block=None):
    """A mod with the unit, or one with another unit and nothing it needs."""
    root = Path(_tmp.mkdtemp(prefix="ut_m2exunits_")) / "mods" / name
    names = (["knight", "knight_b", "knight_c", "knight_ug1", "knight_captain", "foot_knight", "mount_pony"]
             if block else ["swords"])
    files = {f"unit_models/{n}{end}": n for n in names for end in (".mesh", "_england.texture", "_n.texture")}
    files["descr_mount.txt"] = ("type pony\nclass horse\nmodel mount_pony\nradius 1\n" if block
                                else "type mule\nclass horse\nmodel swords\nradius 1\n")
    files["descr_sm_factions.txt"] = "".join(f"faction\t{f}\nculture\tnorthern_european\n\n"
                                             for f in ("england", "france"))
    if block:
        files.update({p: p for p in ("ui/units/england/#Knights.tga", "ui/units/england/#Knights_ug1.tga",
                                     "ui/unit_info/england/Knights_info.tga",
                                     "ui/unit_info/england/Knights_ug1_info.tga")})
    _minimod.write(root, [block + "\n" if block else _minimod.unit("Others")],
                   [_minimod.entry(n) for n in names], files)
    modflags.set_m2ex(Mod(root), m2ex)
    return Mod(root)


try:
    src = make("Src", True, full)
    readable = "foot_knight" in src.modeldb.by_name()
except Exception as exc:                                                    # noqa: BLE001
    readable, src = False, None
    print("   ", exc)
check("the little mod reads", readable)
if readable:
    print("\n4) through the editor and a transfer")

    def save(mod, **body):
        return edit.plan_edit(mod, edit.request_from_dict({"unit": "Knights", **body}))

    p = save(src, soldiers={"skeleton": "knight", "tiers": [{"level": 0, "models": ["knight", "knight_b"]}]})
    check("the Unit Editor writes a mixed unit",
          not p.errors and edu.parse_text(p.edu_text).units[0].soldier_tiers == [(0, ("knight", "knight_b"))])
    said = [w for w in p.warnings if "knight_b" in w]
    check("and says which of its models a faction that has it has no skin on",
          len(said) == 1 and "knight_b (france)" in said[0] and "knight_c" not in said[0])
    p = save(src, field_overrides={"ownership": "england", "era 0": "england"},
             soldiers={"skeleton": "knight", "tiers": [{"level": 0, "models": ["knight", "knight_b"]}]})
    check("...by the owners this save gives it",
          not p.errors and not [w for w in p.warnings if "knight_b" in w])
    p = save(src, field_overrides={"soldier": "knight, 60, 0, 1"},
             soldiers={"skeleton": "", "tiers": [{"level": 0, "models": ["knight", "knight_b"]}]})
    check("with the men the same save gives it",
          not p.errors and dict(edu.block_fields(p.edu_block))["soldiers"] == "60, 0, 1")
    check("an empty level, a level twice or a model the mod lacks is refused",
          all(save(src, soldiers={"skeleton": "", "tiers": t}).errors for t in (
              [], [{"level": 0, "models": []}], [{"level": 1, "models": ["knight"]}] * 2,
              [{"level": 0, "models": ["nobody"]}])))
    src2 = make("Src2", True, mixed)
    p = edit.plan_edit(src2, edit.request_from_dict({"unit": "Knights", "soldiers": {"tiers": None}}))
    check("and back to a soldier line", not p.errors and "soldiers" not in keys(p.edu_block)
          and "soldier" in keys(p.edu_block))
    old = make("Old", False, UNIT)
    check("not on the original game", bool(save(old, soldiers={
        "skeleton": "", "tiers": [{"level": 0, "models": ["knight"]}]}).errors))

    def moved(source, m2ex):
        dst = make("Dst", m2ex)
        plan = transfer.plan_transfer(source, "Knights", dst, transfer.TransferOptions(bring_animations=False))
        transfer.apply_transfer(plan)
        d = Mod(dst.root)
        return plan, next(x for x in d.edu.units if x.type == "Knights"), d

    plan, u, d = moved(src, True)
    have = d.modeldb.by_name()
    check("to an M2EX mod every line comes, and the man on foot's model with it",
          set(VALUES) <= set(keys(u.raw)) and "foot_knight" in have)
    check("the pictures of every armour level come too",
          (d.data / "ui/units/england/#Knights_ug1.tga").is_file()
          and (d.data / "ui/unit_info/england/Knights_ug1_info.tga").is_file())
    check("a foot unit it fights as that is not there is said",
          any("Spearmen" in w for w in plan.warnings))
    plan, u, d = moved(src, False)
    check("to the original game none of them does, and the plan says so",
          not set(VALUES) & set(keys(u.raw)) and any("M2EX" in w for w in plan.warnings)
          and "foot_knight" not in d.modeldb.by_name())
    plan, u, d = moved(src2, False)
    check("a mixed unit arrives with a soldier line, only the models it keeps",
          "soldiers" not in keys(u.raw) and u.armour_ug_models and "knight_b" not in d.modeldb.by_name())

print()
print("ALL PASSED" if all(ok) else f"{ok.count(False)} FAILED", f"({len(ok)} checks)")
sys.exit(0 if all(ok) else 1)
