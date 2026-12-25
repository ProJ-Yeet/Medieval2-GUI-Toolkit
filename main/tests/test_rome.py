"""Rome 1: Rome: Total War's own files, read by the readers Medieval II's go through.

The first part needs no game: a ``.pak`` written here. The rest reads the installed
Rome, when there is one beside Medieval II in the Steam library: every soldier, strat
map, engine and missile model, and its archives.
"""
import struct, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tests import _realmod, _tmp
from unittransfer import cas, gamepack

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

rome = next((p for p in sorted(_realmod.GAME_FOUND.parent.glob("Rome Total War*"))
             if (p / "data" / "descr_model_battle.txt").is_file()), None) if _realmod.GAME_FOUND else None
if rome is None:
    print("SKIPPED part: Rome's own files - no Rome: Total War beside Medieval II")
else:
    print("every model of the installed Rome")
    refused, differs, partly, joints, count = [], [], {}, 0, {}
    for sub in ("models_unit", "models_strat", "models_engine", "models_missile"):
        paths = [p for p in sorted((rome / "data" / sub).iterdir()) if p.suffix.lower() == ".cas"]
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

print(f"\n{sum(ok)}/{len(ok)} checks passed")
sys.exit(0 if all(ok) else 1)
