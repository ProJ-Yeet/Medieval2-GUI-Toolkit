"""Rome 1: Rome: Total War's own files, read by the readers Medieval II's go through.

The first part needs no game: a ``.pak`` and a model list written here. The rest reads
the installed Rome, when there is one beside Medieval II in the Steam library: every
soldier of it and of Barbarian Invasion, strat map, engine and missile model, its archives, its animations and
skeletons, and both its model lists.
"""
import struct, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tests import _realmod, _tmp
from unittransfer import animpack, cas, gamepack, modeltext

ok = []
def check(label, cond):
    ok.append(bool(cond)); print(f"  [{'OK ' if cond else 'FAIL'}] {label}")


print("an archive written here")
game = Path(_tmp.mkdtemp(prefix="ut_rome_"))
(game / "data" / "packs").mkdir(parents=True)
files = {"DATA\\MODELS_UNIT\\ONE.CAS": b"one", "DATA\\UI\\EMPTY.TGA": b"", "DATA\\UI\\TWO.TGA": b"twotwo"}
names = "".join(n + "\0" for n in files)
at, ends = 12 + 2 * len(names) + 4 * len(files), []
for body in files.values():
    at += len(body); ends.append(at)
(game / "data" / "packs" / "ui_0.pak").write_bytes(
    b"PAK0" + struct.pack("<II", len(names), len(files)) + names.encode("utf-16-le")
    + struct.pack(f"<{len(ends)}I", *ends) + b"".join(files.values()))
got = gamepack.packs(game)
check("a .pak under data/packs is found with the .pack files", len(got) == 1)
check("each file is read whole, by a lower-case name with slashes",
      [got[0].read(n.replace("\\", "/").lower()) for n in files] == list(files.values()))
check("and its size is known without reading it", got[0].size_of("data/ui/two.tga") == 6)
(game / "bad.pak").write_bytes(b"PACK" + bytes(20))
try:
    gamepack.RomePack(game / "bad.pak"); check("another file is refused", False)
except gamepack.PackError:
    check("another file is refused", True)

print("a model list written here")
one, two = modeltext.parse("""; a comment
type\t\troman_test
skeleton\tfs_javelinman, fs_swordsman
skeleton_chariot\tfs_chariot_sword

indiv_range\t40
texture\tromans_julii, data/models_unit/textures/julii.tga
texture\tslave, bi/data/models_unit/textures/slave.tga
model_flexi_m\tdata/models_unit/high.cas, 15
model_flexi\tdata/models_unit/lowest.cas, max
model_sprite\tslave, 60.0, data/sprites/slave.spr
model_tri\t400, 0.5f, 0.5f, 0.5f
type\t\tpeasant
skeleton\tfs_dagger,
texture\tdata/models_unit/textures/peasant.tga
model_sprite\t60.0, data/sprites/peasant.spr
""")
check("a blank line inside an entry does not end it", len(one.lods) == 2 and one.name == "roman_test")
check("the paths are given from data/, and max as a distance",
      one.lods == [("models_unit/high.cas", 15.0), ("models_unit/lowest.cas", modeltext.ROME_MAX)])
check("each faction has its texture and its own sprite", [(t.faction, t.texture, t.sprite) for t in one.main_textures]
      == [("romans_julii", "models_unit/textures/julii.tga", ""), ("slave", "models_unit/textures/slave.tga", "sprites/slave.spr")])
check("the skeletons too, by mount", [(a.mount_type, a.primary_skeleton, a.secondary_skeleton) for a in one.animations]
      == [("", "fs_javelinman", "fs_swordsman"), ("chariot", "fs_chariot_sword", "")])
check("a texture and a sprite for every faction", [(t.faction, t.texture, t.sprite) for t in two.main_textures]
      == [("", "models_unit/textures/peasant.tga", "sprites/peasant.spr")])
check("what is not read stays in the entry's own text", "model_tri" in one.raw and "indiv_range" in one.raw)

rome = next((p for p in sorted(_realmod.GAME_FOUND.parent.glob("Rome Total War*"))
             if (p / "data" / "descr_model_battle.txt").is_file()), None) if _realmod.GAME_FOUND else None
if rome is None:
    print("SKIPPED part: Rome's own files - no Rome: Total War beside Medieval II")
else:
    print("every model of the installed Rome")
    refused, differs, partly, joints, count = [], [], {}, 0, {}
    for sub in ("models_unit", "models_strat", "models_engine", "models_missile"):
        paths = [p for game in (rome, rome / "bi") if (game / "data" / sub).is_dir()
                 for p in sorted((game / "data" / sub).rglob("*")) if p.suffix.lower() == ".cas"]
        count[sub] = len(paths)
        for p in paths:
            data = p.read_bytes()
            try:
                scene = cas.read_cas_bytes(data, p.name)
            except cas.CasError as e:
                refused.append(str(e)); continue
            if cas.write_cas(scene) != data:
                differs.append(p.name)
            if scene.notes:
                partly.setdefault(sub, []).append(p.name)
            joints += any(o.weights for o in scene.objects)
    total = sum(count.values())
    check(f"all {total:,} open, {count['models_unit']} of them soldiers and mounts", total and not refused)
    for line in refused[:5]:
        print("         ", line)
    check("and each is written back to its own bytes", not differs)
    print("          read with something left out:", {k: len(v) for k, v in partly.items()})
    check("99 in 100 of the soldiers and mounts are read whole",
          len(partly.get("models_unit", ())) <= count["models_unit"] // 100)
    check(f"the skin over the shoulders is read ({joints} models have it)", joints)
    man = cas.read_cas(rome / "data" / "models_unit" / "unit_roman_hastati_high.cas")
    check("a hastatus has the bones of a soldier of either game",
          {"bone_pelvis", "bone_torso", "bone_Rhand", "bone_Lfoot"} <= set(man.nodes))

    print("its archives")
    packs = gamepack.packs(rome)
    check(f"all of them are read ({len(packs)}, {sum(len(p.entries) for p in packs):,} files)",
          packs and len(packs) == len(list((rome / "data" / "packs").glob("*.pak"))))
    check("each ends where its last file does",
          all(max(o + s for o, _f, s, _p in p.entries.values()) == p.path.stat().st_size for p in packs))
    dds = [(p, n) for p in packs for n in list(p.entries)[::25] if n.endswith(".dds")]
    check(f"a texture out of one is a texture ({len(dds)} tried)",
          dds and all(p.read(n)[:4] == b"DDS " for p, n in dds))

    for game in (rome, rome / "bi"):
        if not (game / "data" / "animations" / "pack.idx").is_file():
            continue
        print("the animations, skeletons and models of", game.name)
        p = animpack.Packs(game / "data" / "animations")
        with open(p.anims.dat_path, "rb") as f:
            raw = [p.anims.read_entry(e, f) for e in p.anims.entries]
        anims = [animpack.PackedAnimation(b) for b in raw]
        check(f"all {len(anims):,} animations are Rome's and write back to their own bytes",
              all(a.rome and a.to_bytes() == b for a, b in zip(anims, raw)))
        # a step is how far the root moved over two frames, which nothing but the
        # right offsets would give
        near = [all(abs(a.control[6 * i + 6 + j] - a.control[6 * i + j] - a.steps[3 * i + j]) < 2e-3
                    for i in range(a.frames // 2) for j in range(3)) for a in anims]
        check(f"their steps are the root motion's own ({sum(near):,})", sum(near) > 0.99 * len(near))
        skels = list(animpack.iter_skeletons(p))
        check(f"all {len(skels)} skeletons too, 300 slots each",
              all(s.rome and len(s.slots) == 300 and s.to_bytes() == p.skels.read_entry(e) for e, s in skels))
        check("and every animation they name is in the pack", all(x in p.anims for _e, s in skels for x in s.animation_paths()))
        man = p.skeleton("fs_swordsman")
        body = cas.read_cas(rome / "data" / "models_unit" / "unit_roman_hastati_high.cas")
        check("a swordsman's bones are his model's, less the Scene Root",
              [b.parent + 1 for b in man.bones] == body.parents[1:])
        models = modeltext.parse((game / "data" / modeltext.TEXT_REL).read_text(encoding="latin-1"))
        found = lambda rel: any((g / "data" / rel).is_file() for g in (game, rome))      # noqa: E731
        check(f"all {len(models)} models have a body, and every one is there",
              all(m.lods and all(found(rel) for rel, _d in m.lods) for m in models))
        check("and a skeleton the pack holds", all(a.primary_skeleton in p.skels for m in models for a in m.animations))

print(f"\n{sum(ok)}/{len(ok)} checks passed")
sys.exit(0 if all(ok) else 1)
