"""Rome 5, 6 and 7: a Medieval II unit into a mod of Rome: Total War.

The first part needs no game: the sheet laid together, the one man taken out of a model that
deals out several, and the weapon lines. The rest ports units of the installed Medieval II into
a temporary folder that counts as a mod of the installed Rome (``tests/_rome.py``).
"""
import io, struct, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import numpy as np

from tests import _realmod, _rome, _tmp
from unittransfer import animpack, cas, config, edu, mesh, rome, romeback, romeport, transfer, vocab
from unittransfer.mod import Mod, ModDataError

ok = []
def check(label, cond):
    ok.append(bool(cond)); print(f"  [{'OK ' if cond else 'FAIL'}] {label}")


tmp = Path(_tmp.mkdtemp(prefix="ut_romeback_"))
config.CONFIG_DIR, config.BACKUP_DIR = tmp / "cfg", tmp / "cfg" / "backups"
config.SETTINGS_PATH, config.LOG_PATH = tmp / "cfg" / "settings.json", tmp / "cfg" / "transfers.json"
config._cache_dir = tmp / "cache"
config._cache_dir.mkdir()

print("one sheet of two")
from PIL import Image                                                      # noqa: E402


def picture(name, colour, size=64, kind="DXT5"):
    out = io.BytesIO()
    Image.new("RGBA", (size, size), colour).save(out, "DDS", pixel_format=kind)
    head = bytearray(out.getvalue()[:128])
    body, n = [], size
    while n:
        one = io.BytesIO()
        Image.new("RGBA", (n, n), colour).save(one, "DDS", pixel_format=kind)
        body.append(one.getvalue()[128:])
        n //= 2
    struct.pack_into("<I", head, 28, len(body))
    (tmp / name).write_bytes(bytes(head) + b"".join(body))
    return tmp / name


red, blue = picture("a.dds", (200, 0, 0, 255), kind="DXT1"), picture("b.dds", (0, 0, 200, 255))
sheet = romeback._sheet(red, blue)
im = Image.open(io.BytesIO(sheet)).convert("RGBA")
check("the figure's left and the attachments' right, twice as wide as high",
      im.size == (128, 64) and im.getpixel((10, 30))[0] > 190 and im.getpixel((100, 30))[2] > 190)
check("solid where they were solid, though one was DXT1", im.getpixel((10, 30))[3] == im.getpixel((100, 30))[3] == 255)
check("with every smaller copy", struct.unpack_from("<I", sheet, 28)[0] == 7
      and len(sheet) == 128 + sum(16 * max(1, (128 >> i) // 4) * max(1, (64 >> i) // 4) for i in range(7)))
alone = Image.open(io.BytesIO(romeback._sheet(red, None))).convert("RGBA")
check("a man with one sheet has it on both halves", alone.size == (128, 64) and alone.getpixel((100, 30))[0] > 190)
unlike = Image.open(io.BytesIO(romeback._sheet(red, picture("c.dds", (0, 0, 200, 255), 128)))).convert("RGBA")
check("two of unlike size are still one sheet", unlike.size[0] == 2 * unlike.size[1] and unlike.getpixel((3, 9))[0] > 190
      and unlike.getpixel((unlike.size[0] - 4, 9))[2] > 190)
clear = romeback._opaque(np.frombuffer(struct.pack("<HHI", 0x001F, 0xF800, 0xFFFFFFFF), np.uint8).reshape(1, 8))
check("a DXT1 picture's clear dots stay clear", np.asarray(Image.open(io.BytesIO(romeback._dds_head(4, 4, 1) + clear.tobytes())).convert("RGBA"))[..., 3].max() == 0)

print("one man of several")
group = lambda name, *tri: mesh.MeshGroup(name, "", list(tri))                                    # noqa: E731
men = mesh.MeshFile("m", "")
men.groups = [group("head0", 0, 1, 2), group("head0", 3, 4, 5), group("Body0", 6, 7, 8), group("primaryactive0", 9, 10, 11),
              group("primarypassive0", 12, 13, 14)]
check("there are as many as the part with the most kinds", romeback.looks(men) == 2)
check("each is one of every part, with nothing in his scabbard",
      [[g.indices[0] for g in romeback._one_man(men, i)] for i in (0, 1)] == [[0, 6, 9], [3, 6, 9]])

print("the weapon lines")
check("Medieval II's words are Rome's", romeback._stat("11, 2, javelin, 35, 2, thrown, missile_mechanical, piercing, spear, 25, 0.6", "pilum")
      == "11, 2, pilum, 35, 2, thrown, archery, piercing, spear, 25, 1" and
      romeback._stat("7, 2, no, 0, 0, melee, melee_blade, piercing, sword, 25, 1", "") == "7, 2, no, 0, 0, melee, blade, piercing, sword, 25, 1")
check("a shot's own effect is left out, and no weapon is none at all",
      romeback._stat("14, 1, bullet, 120, 20, missile, missile_gunpowder, piercing, none, musket_shot_set, 25, 1", "arrow")
      == "14, 1, arrow, 120, 20, missile, archery, piercing, none, 25, 1"
      and romeback._stat("0, 0, no, 0, 0, no, melee_simple, blunt, none, 25, 1", "") == "0, 0, no, 0, 0, no, no, no, none, 25, 1")

game = _rome.install()
plain = _realmod.GAME_FOUND if game else None
if game is None or not ((plain / "packs").is_dir() or (plain / "data").is_dir()):
    print("SKIPPED part: Medieval II's own units - no Rome: Total War beside Medieval II")
else:
    folder = _rome.beside(game, tmp / "mine")
    (folder / "data").mkdir(parents=True)
    source, dest = Mod(plain), Mod(folder)
    check("a mod with nothing in it is a Rome mod", rome.is_rome(dest) and dest.edu.units)
    words, before = vocab.ROME_STATIC, _rome.state(folder)
    fac = {f: "romans_julii" for f in source.faction_cultures}
    options = lambda: transfer.TransferOptions(include_mount=False, include_engine=False, sound_mode="none", faction_map=dict(fac))   # noqa: E731
    print("men, riders, elephants and engines")
    for name, first, on in (("Town Militia", "spear", ""), ("Longbowmen", "bow", ""), ("Dismounted Feudal Knights", "sword", ""),
                            ("Mailed Knights", "spear", "horse"), ("Javelinmen", "javelin", ""), ("Elephants", "", "elephant"), ("NE Catapult", "", ""),
                            ("NE Ballista", "", "")):
        p = romeback.port(source, name, dest)
        u, e = p.mod.edu.by_type()[name], p.mod.modeldb.entries[0]
        label = next(c["label"] for c in p.moves[0]["choices"] if c["id"] == p.moves[0]["pick"])
        got = dict(edu.block_fields(u.raw))
        check(f"{name} moves as {label}" + (f", on {p.mount['pick']}" if p.mount else "") + (f", with a {p.engine['pick']}" if p.engine else ""),
              (not first or romeport._weapon(label) == first) and (not on or dest.mount_def(p.mount["pick"]).mount_class == on)
              and (not p.engine or dest.engine_defs(p.engine["pick"])))
        check("  every word on his lines is one of Rome's", all(w.strip().lower() in words["unit_attr"] for w in got["attributes"].split(","))
              and got["class"] in words["class"] and got["voice_type"] in words["voice_type"]
              and got["stat_pri"].split(",")[6].strip() in ("blade", "simple", "archery", "siege", "no"))
        scenes = [cas.read_cas(p.mod.data / rel) for rel, _d in e.lods]
        pattern, _held = romeback._pattern(dest, e.animations[0].primary_skeleton, "")
        check("  each model on the bones Rome's man of those moves has", all([n.lower() for n in s.nodes] == [n.lower() for n in pattern.nodes] for s in scenes))
        hung = {o.name: s.nodes[cas.hung_from(o)].lower() for s in scenes for o in s.objects if o.kind == cas.STATIC_MESHES}
        check(f"  his weapons hang from his hands ({', '.join(f'{k}: {v}' for k, v in hung.items())})", all(v in ("bone_rhand", "bone_lhand", "bone_lelbow") for v in hung.values()))
        sheets = [Image.open(io.BytesIO((p.mod.data / t.texture).read_bytes())) for t in e.main_textures]
        check("  one sheet a faction, twice as wide as high, and no normal map", sheets and all(s.size[0] == 2 * s.size[1] for s in sheets)
              and not any(t.normal for t in e.main_textures))
        plan = transfer.plan_transfer(p.mod, name, dest, options())
        check("  and the transfer has nothing missing", not (plan.base_error or plan.errors or plan.missing_assets or plan.missing_models))
    print("which man, and whose movements")
    first = romeback.port(source, "Town Militia", dest)
    other = romeback.port(source, "Town Militia", dest, {"look": 1})
    near = lambda p: (p.mod.data / p.mod.modeldb.entries[0].lods[0][0]).read_bytes()                # noqa: E731
    check(f"he is one of {first.looks['of']}, and another pick is another man", first.looks["of"] > 1 and near(first) != near(other) and other.looks["pick"] == 1)
    check("the same pick is made once", romeback.port(source, "Town Militia", dest).mod is first.mod)
    joint = [s for s in (cas.read_cas(first.mod.data / rel) for rel, _d in first.mod.modeldb.entries[0].lods) if any(o.kind == cas.JOINT_MESHES for o in s.objects)]
    listed = (first.mod.data / "descr_model_battle.txt").read_text("latin-1")
    check("a level whose shoulders share their skin says so, else the game shows holes", joint and listed.count("model_flexi_m") >= len(joint))
    offered = lambda p: "own" in [c["id"] for c in p.moves[0]["choices"]]                          # noqa: E731
    check("a mod that plays the game's animations has nowhere to put his own, and that is said", not offered(first)
          and any("animation packs" in s for s in first.left))
    animpack.apply_own_copy(dest)
    before, dest = _rome.state(folder), Mod(folder)
    own = romeback.port(source, "Town Militia", dest, {"moves": {first.moves[0]["entry"]: "own"}})
    check("his own Medieval II animations can be brought too", own.moves[0]["pick"] == "own" and (own.mod.data / "animations/pack.idx").is_file()
          and own.mod.modeldb.entries[0].animations[0].primary_skeleton != first.mod.modeldb.entries[0].animations[0].primary_skeleton)
    for name, word in (("Elephant Artillery", "guns"), ("dhow", "ship")):
        unit = next((u.type for u in source.edu.units if u.type.lower() == name.lower()), None)
        if unit is None:
            print(f"SKIPPED {name}: not in this Medieval II"); continue
        try:
            romeback.port(source, unit, dest); check(f"{name} is refused by name", False)
        except ModDataError as e:
            check(f"{name} is refused by name", word in str(e))

    print("written into the mod, and undone")
    for p, name in ((first, "Town Militia"), (own, "Town Militia")):
        plan = transfer.plan_transfer(p.mod, name, Mod(folder), options())
        rec = transfer.apply_transfer(plan)
        after = Mod(folder)
        u = after.edu.by_type()[name]
        e = after.modeldb.by_name()[u.soldier_model.lower()]
        check("the unit, its model and its sheets are there, the files named by the mod's folder", u.ownership == ["romans_julii"]
              and all((folder / "data" / x).is_file() for x in [r for r, _d in e.lods] + [t.texture for t in e.main_textures])
              and "mine/data/models_unit/" in (folder / "data/descr_model_battle.txt").read_text("latin-1"))
        check("with its name and its card", after.loc.get(u.dictionary).name == "Town Militia" and after.find_unit_card(u, "romans_julii") is not None)
        check("the game's own units are still there", len(after.edu.units) == len(dest.edu.units) + 1)
        transfer.undo(rec["id"])
        check("and Undo leaves the folder as it was", _rome.state(folder) == before)

print(f"\n{sum(ok)}/{len(ok)} checks passed")
sys.exit(0 if all(ok) else 1)
