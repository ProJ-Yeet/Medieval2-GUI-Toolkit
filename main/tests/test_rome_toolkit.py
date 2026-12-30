"""Rome 2: Rome: Total War in the toolkit - its mod list, its units, models and actions.

The first part needs no game: a Rome made of empty folders, and a model written here. The
rest reads the installed Rome and Barbarian Invasion, when they are beside Medieval II in
the Steam library.
"""
import json, re, struct, sys
from array import array
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tests import _realmod, _tmp
from unittransfer import animpack, animview, bmdb, cas, config, factions, mesh, modfork, rome, skelslots, transfer
from unittransfer.mod import Mod, ModDataError
from unittransfer.payloads import build_units_response
from unittransfer.registry import Registry

ok = []
def check(label, cond):
    ok.append(bool(cond)); print(f"  [{'OK ' if cond else 'FAIL'}] {label}")


tmp = Path(_tmp.mkdtemp(prefix="ut_rome2_"))
config.CONFIG_DIR, config.BACKUP_DIR = tmp / "cfg", tmp / "cfg" / "backups"
config.SETTINGS_PATH, config.LOG_PATH = tmp / "cfg" / "settings.json", tmp / "cfg" / "transfers.json"

print("which folders are Rome's")
game, med2 = tmp / "Rome Total War", tmp / "Medieval II"
for d in (game / "data", game / "bi" / "data", game / "rtr" / "data", game / "tmp",
          med2 / "data", med2 / "mods" / "a_mod" / "data"):
    d.mkdir(parents=True)
(game / "RomeTW.exe").write_bytes(b"")
check("the game and the folders beside its data/ that have one",
      list(rome.folders(game)) == ["Rome Total War", "bi", "rtr"])
check("a Medieval II folder is no Rome, and neither is one of Rome's mods given as the game",
      not rome.folders(med2) and not rome.folders(game / "bi"))
check("each says which game it is", [rome.title(game / n) for n in ("", "bi", "rtr")]
      == ["Rome: Total War", "Rome: Barbarian Invasion", "Rome: Total War"] and rome.title(med2 / "mods" / "a_mod") == "")
check("a mod knows its game off its files", [Mod(p).game for p in (game, game / "bi", med2 / "mods" / "a_mod")]
      == ["rome", "rome", "med2"])
check("it is found beside Medieval II", rome.detect(str(med2)) == str(game) and rome.detect("") is None)

config.save_settings(med2_root=str(med2))
reg = Registry(tmp / "cache")
check("nothing of it is listed until its folder is given", not any(reg.is_rome(n) for n in reg.names()))
config.save_settings(rome_root=str(game))
check("then the game and its mods are", [n for n in reg.names() if reg.is_rome(n)] == ["Rome Total War", "bi", "rtr"])
modfork.install_write_guard()
try:
    open(game / "bi" / "data" / "x.txt", "w"); check("and nothing is written into them", False)
except modfork.ReadOnlyError as e:
    check("and nothing is written into them", "Rome" in str(e) and not (game / "bi" / "data" / "x.txt").exists())
try:
    transfer.plan_transfer(Mod(game), "x", Mod(med2 / "mods" / "a_mod")); check("a transfer between two games is refused", False)
except ModDataError as e:
    check("a transfer between two games is refused", "different games" in str(e))
config.save_settings(rome_root="")
check("taken out of Settings it is out of the list", "bi" not in reg.names() and not modfork.ROME)
core = (ROOT / "web" / "js" / "core.js").read_text(encoding="utf-8")
offered = re.search(r"ROME_MODES=\[(.*?)\]", core).group(1).replace("'", "").split(",")
check("the screens it is offered are screens", offered and all(f"{{id:'{m}'," in core for m in offered))

print("a soldier written here, as a Medieval II model")


def part(name, points, bones=(), node=None):
    o = cas.CasObject(name, skinned=node is None, positions=array("f", points), bones=array("I", bones),
                      normals=array("f", points), uvs=array("f", [0.25, 0.5] * (len(points) // 3)), indices=array("H", [0, 0, 0]))
    # the turn and the place a hung part is written with, which must move nothing
    o._wire = {"header": struct.pack("<I7f", node or 0, 0.0, 0.7071, -0.7071, 0.0, 9.0, 9.0, 9.0)}
    return o


scene = cas.CasScene("man.cas", nodes=["Scene Root", "bone_torso", "bone_cloak_top", "bone_Rhand"], parents=[-1, 0, 1, 1],
                     pivots=array("f", [0, 0, 0, 0, 1, 0, 0, -0.5, -0.25, 0.75, 0, 0]))
scene.objects = [part("Body", [0, 0, 0, 0, 0, -1], [1, 2]), part("primary weapon", [0, 0, 1], node=3), part("Body", [0, 2, 0], [1])]
m = rome.battle_mesh(scene)
at = lambda i: [round(v, 4) for v in m.positions[3 * i:3 * i + 3]]          # noqa: E731
bone = lambda i: m.bones[m.bone_ids[4 * i + 2]]                             # noqa: E731
check("each vertex stands on its bone", at(0) == [0, 1, 0] and at(1) == [0, 0.5, -1.25] and bone(1) == "bone_cloak_top")
check("a part that hangs from a bone is where it says, whatever it is turned by", at(2) == [0.75, 1, 1] and bone(2) == "bone_Rhand")
check("parts of one name are one, and the weapon is Medieval II's",
      [(g.name, len(g.indices)) for g in m.groups] == [("Body", 6), ("primaryactive0", 3)])
check("one sheet spans both units of u", list(m.uvs[:2]) == [0.5, 0.5])
flat = cas.as_mesh(scene)
check("and so it is on a campaign figure, whose hung parts used to lie at its feet",
      [round(v, 4) for v in flat.positions[6:9]] == [0.75, 1, 1] and flat.bones[flat.bone_ids[4 * 2 + 2]] == "bone_Rhand")
other = [("bone_pelvis", -1, (0, 0.5, 0)), ("bone_torso", 0, (0, 0.5, 0)), ("bone_rhand", 1, (0.75, 0, 0))]
m = rome.battle_mesh(scene, other)
check("on a skeleton without the cloak's bone its cloth follows the torso, where it was",
      at(1) == [0, 0.5, -1.25] and bone(1) == "bone_torso" and at(2) == [0.75, 1, 1])
m = rome.battle_mesh(scene, [(n, p, [2 * v for v in x]) for n, p, x in other], 2.0)
check("a skeleton twice the size makes him twice the size", at(1) == [0, 1, -2.5] and at(2) == [1.5, 2, 2])

install = next((p for p in sorted(_realmod.GAME_FOUND.parent.glob("Rome Total War*")) if rome.folders(p)), None) \
    if _realmod.GAME_FOUND else None
if install is None:
    print("SKIPPED part: Rome's own files - no Rome: Total War beside Medieval II")
else:
    for root, units, models in ((install, 265, 211), (install / "bi", 210, 235)):
        if not (root / "data").is_dir():
            continue
        mod = Mod(root)
        print(root.name)
        r = build_units_response(mod)
        named = sum(u["name"] != u["type"] for u in r["units"])
        check(f"{len(r['units'])} units, {named} named, {sum(u['has_card'] for u in r['units'])} with a card",
              len(r["units"]) == units and named > 0.9 * units and sum(u["has_card"] for u in r["units"]) > 0.8 * units)
        check("every faction has a name", all(r["faction_names"].values()))
        entries = mod.modeldb.entries
        views = [mesh.entry_view(e, mod.data, mod) for e in entries]
        check(f"{len(entries)} models, and every file and sheet they name is found",
              len(entries) == models and all(x["exists"] for v in views for x in v["lods"] + v["skins"]))
        packs = animpack.packs_for(mod.data)[0]
        played = {s for e in entries for s in e.skeletons() if s}
        check(f"the bones of all {len(played)} skeletons they play have names",
              all(all(b.name for b in packs.skeleton(s).bones) for s in played))
        filled = {i for _e, sk in animpack.iter_skeletons(packs) for i, _s in sk.filled()}
        check(f"and so has every action ({len(filled)} slots)", all(skelslots.names(i, True) for i in filled))
        # the model's size is its entry's own scale line, not its skeleton's (2026-12-30)
        apart = [e for e in entries if (sk := rome.skeleton_of(mod, e)) is not None and abs(sk.scale - e.scale) > 1e-3]
        check(f"{mod.name}: the models whose size is not their skeleton's: {[e.name for e in apart]}",
              [e.name for e in apart] == ([] if mod.name.lower() == "bi" else ["barb_berserker"]))
        for e in apart:
            src, sk = factions.read_path(mod, e.mesh_files()[0]), rome.skeleton_of(mod, e)
            scene = cas.read_cas(src)
            bones = [(n, b.parent, b.pos) for n, b in zip(scene.nodes[1:], sk.bones)]
            m = rome.read_model(mod, e, src)
            check(f"  {e.name} is drawn at his own {e.scale:g}, on bones at {sk.scale:g}",
                  list(m.positions) == list(rome.battle_mesh(scene, bones, e.scale).positions)
                  and list(m.positions) != list(rome.battle_mesh(scene, bones, sk.scale).positions))
        drawn = [(e, rome.read_model(mod, e, factions.read_path(mod, e.mesh_files()[-1]))) for e in entries[::7]]
        check(f"{len(drawn)} of them drawn, each vertex on bones the skeleton has",
              all(max(x.bone_ids) < len(x.bones) and all(abs(a + b - 1) < 1e-5 for a, b in zip(x.weights[::2], x.weights[1::2]))
                  for _e, x in drawn))
        anim = animview.read(mod.data, "fs_horse", path=packs.skeleton("fs_horse").slots[0].path)
        check("a horse stands at its own height", abs(anim.tracks[1].pivot[1] + anim.tracks[1].pos[1] - 1.41) < 0.05)
        used = bmdb.overview(mod)
        check("the list of models does not count as what uses them",
              "descr_model_battle.txt" not in {x["mentioned_in"] for x in used["entries"]})

    print("a legionary against Medieval II's soldiers")
    mod = Mod(install)
    e = mod.modeldb.by_name()["roman_hastati"]
    m = rome.read_model(mod, e, factions.read_path(mod, e.mesh_files()[0]))
    box = {g.name.lower(): [(min(v), max(v)) for v in zip(*(m.positions[3 * i:3 * i + 3] for i in set(g.indices)))] for g in m.groups}
    (x0, x1), (y0, y1), (z0, z1) = box["secondaryactive0"]
    check("his sword is held where theirs is, pointing ahead", 0.7 < x0 < x1 < 1.02 and 0.4 < y0 < y1 < 0.55 and z0 > -0.2 and z1 > 0.35)
    (x0, x1), (y0, _y1), _z = box["plume"]
    check("his crest is on his head", abs(x0 + x1) < 0.02 and y0 > 0.6)
    check("his shield is on his left arm", box["shield0"][0][1] < 0)

print(f"\n{sum(ok)}/{len(ok)} checks passed")
sys.exit(0 if all(ok) else 1)
