"""Rome 3: a Rome: Total War unit into a Medieval II mod.

The first part needs no game: the choice of moves, the pictures and the unit's lines. The
rest ports units of the installed Rome into the installed Medieval II mods, plans each
through the ordinary transfer and writes one into a small mod in a temporary folder.
"""
import io, struct, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import numpy as np

from tests import _minimod, _realmod, _tmp
from unittransfer import animview, config, edu, mesh, modeldb, rome, romeport, sprites, transfer
from unittransfer.armbake import STANDARD_BONES
from unittransfer.mod import Mod, ModDataError

ok = []
def check(label, cond):
    ok.append(bool(cond)); print(f"  [{'OK ' if cond else 'FAIL'}] {label}")


tmp = Path(_tmp.mkdtemp(prefix="ut_romeport_"))
config.CONFIG_DIR, config.BACKUP_DIR = tmp / "cfg", tmp / "cfg" / "backups"
config.SETTINGS_PATH, config.LOG_PATH = tmp / "cfg" / "settings.json", tmp / "cfg" / "transfers.json"
config._cache_dir = tmp / "cache"
config._cache_dir.mkdir()

print("which moves are chosen")
check("a skeleton's weapon is read off its name, in either game", [romeport._weapon(n) for n in (
    "fs_semi_fast_archer", "MTW2_Fast_Longbowman_String", "fs_hc_javelinman", "MTW2_2HSwordsman", "MTW2_2H_Axe",
    "fs_dagger", "MTW2_Non_Shield_Fast", "MTW2_HR_Lance", "fs_slinger_new", "fs_standard_bearer", "")]
    == ["bow", "bow", "javelin", "two-handed sword", "two-handed axe", "knife", "sword", "lance", "sling", "standard", ""])


def moves(id, first, second="", mount="none", shield=True, units=5, **more):
    a = modeldb.Animation(mount, first, second, ["x_primary"] + ["fs_test_shield"] * shield, [])
    return dict({"id": id, "animations": [a], "units": units, "rides": {mount}, "odd": False, "man": 1.0}, **more)


sets = [moves("sword", "MTW2_Swordsman", units=90), moves("throw", "MTW2_Fast_Javelin", "MTW2_Swordsman", units=2),
        moves("bare", "MTW2_Fast_Javelin", "MTW2_Swordsman", shield=False, units=50), moves("goblin", "MTW2_Goblin_Spear", units=99, odd=True),
        moves("dwarf", "MTW2_Spear", units=99, man=0.65), moves("spear", "MTW2_Fast_Spear", units=1),
        moves("seat", "MTW2_HR_Spear", units=80, rides={"horse"}), moves("rider", "MTW2_HR_Spear", mount="horse"),
        moves("camel", "MTW2_CR_Spear", mount="horse", rides={"camel"}, units=1)]
entry = lambda *skeletons: modeldb.ModelEntry("man", 1.0, [], [], [], [modeldb.Animation("none", *skeletons, [], [])], -1, [0.0] * 6)  # noqa: E731
pick = lambda e, mounted="none", shield=True, by="": romeport._moves(sets, e, mounted, shield, by)[0]["id"]      # noqa: E731
check("a legionary throws and then draws a sword behind a shield", pick(entry("fs_javelinman", "fs_swordsman")) == "throw")
check("without a shield he takes the set without one", pick(entry("fs_javelinman", "fs_swordsman"), shield=False) == "bare")
check("a spearman is no goblin, no dwarf and no horseman off his horse", pick(entry("fs_spearman", "")) == "spear")
check("a rider takes a rider's, and a camel's rider a camel's",
      [pick(entry("fs_hc_spearman", ""), m) for m in ("horse", "camel")] == ["rider", "camel"])
check("a swordsman with no swordsman's moves to take fights as a spearman, never as an archer", romeport._moves(
    [moves("bow", "MTW2_CR_Bow", "MTW2_CR_Sword", mount="horse", units=50), moves("spear", "MTW2_CR_Spear", mount="horse", units=1)],
    entry("fs_hc_swordsman", ""), "horse", True, "")[0]["id"] == "spear")
check("what the user picks is taken", pick(entry("fs_spearman", ""), by="sword") == "sword")
try:
    pick(entry("fs_spearman", ""), "elephant"); check("no set at all is said", False)
except ModDataError as e:
    check("no set at all is said", "elephant" in str(e))

print("the pictures")
from PIL import Image                                                      # noqa: E402
flat = romeport._flat((256, 128))
im = Image.open(io.BytesIO(flat)).convert("RGBA")
check("the flat normal map is a picture of its size, pointing straight out",
      im.size == (256, 128) and max(abs(a - b) for a, b in zip(im.getpixel((200, 90)), (128, 128, 255, 0))) < 8)
check("with every smaller copy, and a .texture takes it", len(flat) == 128 + sum(
    16 * max(1, (256 >> i) // 4) * max(1, (128 >> i) // 4) for i in range(9)) and sprites.dds_to_texture(flat)[48:] == flat)
alpha = [0, 15, 8, 3] * 4
head = bytearray(romeport._flat((4, 4))[:128]); head[84:88] = b"DXT3"
three = bytes(head) + sum(a << 4 * i for i, a in enumerate(alpha)).to_bytes(8, "little") + struct.pack("<HHI", 0xF800, 0x001F, 0x1B1B1B1B)
five = romeport._dxt5(three)
a, b = (Image.open(io.BytesIO(x)).convert("RGBA").tobytes() for x in (three, five))
check("a DXT3 picture is the same picture in DXT5", five[84:88] == b"DXT5" and max(abs(p - q) for p, q in zip(a, b)) <= 19
      and all(p == q for p, q in zip(a[::4] + a[1::4] + a[2::4], b[::4] + b[1::4] + b[2::4])))

print("the small mods it is made from")
import os, time                                                             # noqa: E402
for name, days in (("old", 8), ("used", 8), ("new", 1)):
    (tmp / "ports" / name / "data").mkdir(parents=True)
    os.utime(tmp / "ports" / name, (time.time() - days * 86400,) * 2)
romeport.drop_old(tmp / "ports", {"used": None})
check("one over a week old is cleared, unless it is in use", sorted(p.name for p in (tmp / "ports").iterdir()) == ["new", "used"])

print("the unit's lines")
BLOCK = """type             test hastati
dictionary       test_hastati      ; Hastati
category         infantry
class            light
voice_type       Heavy_1
soldier          man, 40, 0, 1
officer          roman_standard
mount_effect     elephant -8, chariot -4
attributes       sea_faring, can_sap, general_unit, hardy
formation        1, 2, 2, 3, 4, square, phalanx, testudo
stat_health      1, 0
stat_pri         11, 2, pilum, 35, 2, thrown, blade, piercing, spear, 25 ,1
stat_pri_attr    prec, thrown ap
stat_sec         7, 2, no, 0, 0, melee, simple, fire, sword, 25 ,1
stat_sec_attr    no
stat_pri_armour  5, 4, 5, metal
stat_cost        1, 440, 170, 50, 70, 440
ownership        roman
"""
unit, left = edu.parse_text(BLOCK).units[0], []
text = romeport._block(unit, ["julii", "brutii"], "", {"stat_pri": "javelin"}, False, left)
got = dict(edu.block_fields(edu.parse_text(text).units[0].raw))
check("the numbers stay and the words are Medieval II's", got["stat_pri"] == "11, 2, javelin, 35, 2, thrown, missile_mechanical, piercing, spear, 25, 1"
      and got["stat_sec"] == "7, 2, no, 0, 0, melee, melee_blade, piercing, sword, 25, 1" and got["voice_type"] == "Heavy")
check("two attributes in one are two", got["stat_pri_attr"] == "prec, thrown, ap")
check("a regiment costs more to train again, as theirs do", got["stat_cost"] == "1, 440, 170, 50, 70, 440, 4, 110")
check("its owners own it in every era", [got[k] for k in ("ownership", "era 0", "era 2")] == ["julii, brutii"] * 3)
check("what Medieval II has not is left out", got["attributes"] == "sea_faring, hardy, can_withdraw" and got["mount_effect"] == "elephant -8"
      and got["formation"] == "1, 2, 2, 3, 4, square, schiltrom")
check("and each of it is said", len(left) == 4 and "can_sap" in left[0] and "bodyguard" in left[1])
check("a pikeman keeps his phalanx", "phalanx" in romeport._block(unit, ["julii"], "", {"stat_pri": "javelin"}, True, []))

install = next((p for p in sorted(_realmod.GAME_FOUND.parent.glob("Rome Total War*")) if rome.folders(p)), None) \
    if _realmod.GAME_FOUND else None
plain = _realmod.GAME_FOUND if install else None
if install is None or not ((plain / "packs").is_dir() or (plain / "data").is_dir()):
    print("SKIPPED part: Rome's own units - no Rome: Total War beside Medieval II")
else:
    source, dest = Mod(install), Mod(plain)
    print("into", dest.name)
    fac = {f: "england" for f in source.faction_cultures}
    options = lambda: transfer.TransferOptions(include_mount=False, sound_mode="none", faction_map=dict(fac))       # noqa: E731
    for name, first in (("roman hastati", "javelin"), ("greek archer", "bow"), ("roman light cavalry", "spear"), ("merc bedouin", "spear")):
        p = romeport.port(source, name, dest)
        row = p.moves[0]
        label = next(c["label"] for c in row["choices"] if c["id"] == row["pick"])
        e = p.mod.modeldb.entries[0]
        check(f"{name} moves as {label}" + (f" on a {p.mount['pick']}" if p.mount else ""),
              romeport._weapon(label) == first and (not p.mount or dest.mount_def(p.mount["pick"])))
        models = [mesh.read_mesh(p.mod.data / rel) for rel, _d in e.lods]
        check("  each model on the bones Medieval II's soldiers have, weights whole",
              all([b for b in m.bones] == [n for n, _s in STANDARD_BONES] and m.bone_links == [s for _n, s in STANDARD_BONES]
                  and all(abs(a + b - 1) < 1e-5 for a, b in zip(m.weights[::2], m.weights[1::2])) for m in models))
        held = {g.name: {models[0].bones[models[0].bone_ids[4 * v + 2]] for v in g.indices} for g in models[0].groups}
        check("  his weapon turns in his grip and his shield is on his forearm", held["primaryactive0"] == {"bone_weapon01"}
              and held.get("shield0", {"bone_lelbow"}) == {"bone_lelbow"})
        check("  a skin for each faction it had, each with its normal map, all there",
              e.main_textures and all((p.mod.data / x).is_file() for t in e.main_textures for x in (t.texture, t.normal)))
        plan = transfer.plan_transfer(p.mod, name, dest, options())
        check("  and the transfer has nothing missing", not (plan.base_error or plan.missing_assets or plan.missing_models or plan.missing_skeletons
                                                             or plan.missing_weapon_skeletons))
        anim = animview.read(dest.data, e.animations[0].primary_skeleton,
                             path=next(s.path for s in animview.packs_for(dest.data)[0].skeleton(e.animations[0].primary_skeleton).slots if s))
        body = {b for g, bones in held.items() for b in bones} - {"bone_weapon01"}
        check("  every bone he uses is in the action played", body <= {t.name.lower() for t in anim.tracks})
    print("what Medieval II holds otherwise")
    lods = lambda q: [mesh.read_mesh(q.mod.data / rel) for rel, _d in q.mod.modeldb.entries[0].lods]           # noqa: E731
    size = lambda m, part: [round(float(b - a), 2) for a, b in zip(romeport._part(m, part)[1].min(0), romeport._part(m, part)[1].max(0))]  # noqa: E731
    legion = lods(romeport.port(source, "roman hastati", dest))
    pilum = romeport._part(legion[0], "primaryactive0")[1]
    check("a pilum's point is before the hand, on every model", np.ptp(pilum[pilum[:, 2] > 0.98][:, :2], axis=0).max() < 0.005
          and all(abs(size(m, "primaryactive0")[2] - 1.98) < 0.05 for m in legion))
    wide, deep, high = size(legion[0], "shield0")
    check(f"a scutum stands upright on the forearm, its face out ({wide} wide, {high} high)", high > 1.0 and wide < 0.6 and deep < 0.3
          and all(size(m, "shield0")[2] > 1.0 for m in legion))
    lit, m = [], legion[0]
    for g in (g for g in m.groups if g.name == "shield0"):
        for tri in zip(*[iter(g.indices)] * 3):
            p0, p1, p2 = (np.array(m.positions[3 * v:3 * v + 3]) for v in tri)
            face = np.cross(p1 - p0, p2 - p0)
            lit.append(float(face @ sum(np.array(m.normals[3 * v:3 * v + 3]) for v in tri)) / 3 / np.linalg.norm(face))
    check(f"its light with it: every face looks where its normals do ({len(lit)} faces)", len(lit) > 10 and min(lit) > 0.9)
    nile = [size(m, "shield0") if romeport._part(m, "shield0")[0] else None for m in lods(romeport.port(source, "egyptian nile infantry", dest))]
    check(f"the Nile infantry's too, whose nearest model calls it Plane01 ({nile})", None not in nile and all(s[2] > 0.95 and s[0] < 0.7 for s in nile))
    spear = romeport._part(lods(romeport.port(source, "roman triarii", dest))[0], "primaryactive0")[1]
    check("a spear with a spike at its foot is not turned", spear[:, 2].max() > 2 and spear[:, 2].min() > -1.2)
    bow = romeport._part(lods(romeport.port(source, "greek archer", dest))[0], "primaryactive0")[1]
    check("nor a bow", bow[:, 0].max() < -0.4)
    p = romeport.port(source, "roman hastati", dest, {"moves": {"roman_hastati": p.moves[0]["choices"][0]["id"]}})
    again = romeport.port(source, "roman hastati", dest)
    check("another pick is another mod, and the same one is made once",
          again.mod is romeport.port(source, "roman hastati", dest).mod and again.moves[0]["pick"] != "")
    check("a unit of a culture has the cards of its factions", len(list((again.mod.data / "ui" / "units").iterdir())) >= 4)
    print("elephants and siege engines")
    beast = romeport.port(source, "carthaginian elephant forest", dest)
    crew = beast.mod.edu.by_type()["carthaginian elephant forest"]
    check(f"an elephant's crew rides a {beast.mount['pick']}, as many as it seats", dest.mount_def(beast.mount["pick"]).mount_class == "elephant"
          and crew.mount == beast.mount["pick"] and int(dict(edu.block_fields(crew.raw))["soldier"].split(",")[2]) > 0)
    undressed = romeport.dress(dest, beast.mount["pick"], ["england", "timurids"])
    check("a faction the elephant has no skin for is found, for the game would not draw it", list(undressed.values()) == [["england"]])
    plan = transfer.plan_transfer(beast.mod, crew.type, dest, options())
    plan.give_skins = undressed
    check("  and the transfer has nothing missing", not (plan.base_error or plan.missing_assets or plan.missing_models or plan.missing_skeletons))
    for name, theirs in (("roman onager", "catapult"), ("roman scorpion", "ballista")):
        p = romeport.port(source, name, dest)
        u = p.mod.edu.by_type()[name]
        check(f"{name} is served as a {p.engine['pick']}", theirs in p.engine["pick"].lower() and u.engine == p.engine["pick"]
              and dest.engine_defs(u.engine) and not transfer.plan_transfer(p.mod, name, dest, options()).missing_assets)
    for name, word in (("naval boats", "ship"), ("barb wardogs briton", "has no model"), ("barb chariot light briton", "no chariot")):
        try:
            romeport.port(source, name, dest); check(f"{name} is refused by name", False)
        except ModDataError as e:
            check(f"{name} is refused by name", word in str(e))

    print("written into a small mod, and undone")
    root = tmp / "small"
    small = _minimod.write(root, [_minimod.unit("Old Guard", "swords")], [_minimod.entry("swords")], {
        "descr_sm_factions.txt": "faction\t\tengland\nculture\t\tnorthern_european\n", "text/export_units.txt": "¬\r\n{Old_Guard}Old Guard\r\n".encode("utf-16"),
        "descr_projectile.txt": again.mod.data.joinpath("descr_projectile.txt").read_bytes()})
    before = {f.relative_to(small).as_posix(): f.read_bytes() for f in small.rglob("*") if f.is_file()}
    small_mod = Mod(root)
    plan = transfer.plan_transfer(again.mod, "roman hastati", small_mod, options())
    rec = transfer.apply_transfer(plan)
    after = Mod(root)
    u = after.edu.by_type().get("roman hastati")
    e = after.modeldb.by_name().get("roman_hastati")
    check("the unit, its model and its name are there", u is not None and u.ownership == ["england"] and e is not None
          and after.loc.get(u.dictionary).name == "Hastati" and all((small / x).is_file() for x in e.mesh_files() + e.texture_files() if x))
    check("with the card of the house it came from", after.find_unit_card(u) is not None)
    transfer.undo(rec["id"])
    check("and Undo puts back every byte", {f.relative_to(small).as_posix(): f.read_bytes() for f in small.rglob("*") if f.is_file()
                                            and not f.name.endswith(".strings.bin")} == before)

print(f"\n{sum(ok)}/{len(ok)} checks passed")
sys.exit(0 if all(ok) else 1)
