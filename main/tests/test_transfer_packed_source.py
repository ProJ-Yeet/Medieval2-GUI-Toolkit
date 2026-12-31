"""A unit brought out of a mod that keeps its files in its own archives (a Kingdoms
campaign) arrives as whole as one out of a mod whose files are loose (2026-12-31).

    python -m tests.test_transfer_packed_source

Two things used to stay behind, and only when the source was packed:

* the textures baked into a siege engine's mesh: the engine stood there black;
* the sheets of a sprite that takes a new name because the destination has another
  sprite at its path: the sheets kept the old name, and the unit was not drawn from
  far away. The same sprite brought twice also got a new name each time.

Every check runs on the same made-up source twice, loose and packed.
"""
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tests import _minimod, _pack                                 # noqa: E402
from tests._tmp import mkdtemp                                    # noqa: E402
from unittransfer import config, gamepack                         # noqa: E402
from unittransfer.mod import Mod                                  # noqa: E402
from unittransfer.transfer import TransferOptions, apply_transfer, plan_transfer, undo  # noqa: E402

tmp = Path(mkdtemp(prefix="ut_packedsrc_"))
config.CONFIG_DIR, config.SETTINGS_PATH, config.LOG_PATH, config.BACKUP_DIR = (
    tmp / "cfg", tmp / "s.json", tmp / "log.json", tmp / "backups")
gamepack.RECHECK_SECONDS = 0
ok = []


def check(label, cond):
    ok.append(bool(cond))
    print(f"  [{'OK ' if cond else 'FAIL'}] {label}")


def mesh_with(*textures):
    blob = b"\0" * 16
    for t in textures:
        blob += struct.pack("<I", len(t)) + t.encode() + b"\0" * 8
    return blob


ENGINE = ("type                mangonel\nculture             all\nclass               catapult\n\n"
          "engine_model_group  normal\nengine_skeleton     mangonel_skel\n"
          "engine_mesh         siege_engines/mangonel.mesh, 40.0\n"
          "engine_mesh         siege_engines/stock.mesh, max\n\n")
SKIN, NORMAL = "siege_engines/textures/mangonel.texture", "siege_engines/textures/mangonel_normal.texture"
STOCK = "siege_engines/textures/stock.texture"
SPR = "unit_sprites/crew.spr"
SHEETS = {f"unit_sprites/crew_{i:03d}.texture": f"the source's sheet {i}".encode() for i in range(2)}
ASSETS = {
    "siege_engines/mangonel.mesh": mesh_with("data/" + SKIN, "data\\" + NORMAL.replace("/", "\\")),
    SKIN: b"wood", NORMAL: b"bumps",
    "unit_models/crew.mesh": b"mesh", "unit_models/mate.mesh": b"another mesh", "unit_models/crew_england.texture": b"skin", "unit_models/crew_n.texture": b"normal",
    SPR: b"the source's sprite", **SHEETS,
}
UNITS = [_minimod.unit("Mangonel", "crew", category="siege", lines="engine           mangonel\n"),
         _minimod.unit("Crew", "crew"), _minimod.unit("Mate", "mate")]
MODELS = [_minimod.entry("crew"),                               # and a second model drawn by the same sprite
          _minimod.entry("mate", texture="unit_models/crew_england.texture")
          .replace("unit_sprites/mate.spr", SPR).replace("unit_models/mate_n.", "unit_models/crew_n.")]


def build(name, packed, dest_files):
    """A game with the source, its files loose or packed, and a destination."""
    game = tmp / name
    (game / "packs").mkdir(parents=True)
    _pack.write_pack(game / "packs" / "data_0.pack", {
        "data/siege_engines/stock.mesh": mesh_with("data/" + STOCK), "data/" + STOCK: b"the game's"})
    src, dst = game / "mods" / "Campaign", game / "mods" / "Plain"
    _minimod.write(src, UNITS, MODELS,
                   {"descr_engines.txt": ENGINE, **({} if packed else ASSETS)})
    if packed:
        (src / "packs").mkdir()
        _pack.write_pack(src / "packs" / "data_0.pack", {f"mods/campaign/data/{r}": b for r, b in ASSETS.items()})
    _minimod.write(dst, [_minimod.unit("Spearmen")], [_minimod.entry("swords")], dest_files)
    return Mod(src), dst


def planned(p):
    return {rel: Path(src).read_bytes() for src, rel in p.asset_files}


for packed in (False, True):
    kind = "packed" if packed else "loose"
    print(f"== the source's files are {kind} ==")

    src, root = build(f"{kind}_new", packed, {})
    p = plan_transfer(src, "Mangonel", Mod(root), TransferOptions())
    got = planned(p)
    check("an engine the destination does not have brings its mesh and the textures baked into it",
          got.get("siege_engines/mangonel.mesh") == ASSETS["siege_engines/mangonel.mesh"]
          and got.get(SKIN) == b"wood" and got.get(NORMAL) == b"bumps")
    check("  a mesh and texture of the base game's are left to the game",
          not {r for r in got if "stock" in r})
    check("  and the sprite comes under its own name, with its sheets",
          not p.sprite_renames and got.get(SPR) == ASSETS[SPR] and all(got.get(r) == b for r, b in SHEETS.items()))

    # what an earlier transfer left: the block and the mesh, and no textures
    src, root = build(f"{kind}_half", packed, {
        "descr_engines.txt": ENGINE, "siege_engines/mangonel.mesh": ASSETS["siege_engines/mangonel.mesh"],
        NORMAL: b"the destination's own"})
    p = plan_transfer(src, "Mangonel", Mod(root), TransferOptions())
    got = planned(p)
    check("an engine it has already gets the texture that is missing, and only that one",
          got.get(SKIN) == b"wood" and NORMAL not in got and "siege_engines/mangonel.mesh" not in got)

    # a different sprite of the destination's own at the same path
    own = {SPR: b"another sprite", "unit_sprites/crew_000.texture": b"another sheet"}
    src, root = build(f"{kind}_sprite", packed, own)
    data = root / "data"
    p = plan_transfer(src, "Crew", Mod(root), TransferOptions())
    new = p.sprite_renames.get(SPR, "")
    check("a sprite whose place is taken gets a new name", new and new != SPR)
    done = apply_transfer(p)
    sheet = lambda i: data / f"{new[:-4]}_{i:03d}.texture"                                   # noqa: E731
    check("  its sheets are written under that name, as the source has them",
          new and all(sheet(i).is_file() and sheet(i).read_bytes() == b for i, b in enumerate(SHEETS.values())))
    check("  the destination's own sprite and sheet stay as they were, and get no stray sheet beside them",
          all((data / r).read_bytes() == b for r, b in own.items())
          and not (data / "unit_sprites/crew_001.texture").exists())
    check("  and the model names the new one", new in (data / "unit_models/battle_models.modeldb").read_text("latin-1"))
    p2 = plan_transfer(src, "Mate", Mod(root), TransferOptions())
    check("bringing the same sprite again uses the copy that is there, not a second one", p2.sprite_renames == {SPR: new})
    undo(done["id"])
    check("Undo takes the sheets away again", not list(data.glob("unit_sprites/crew_*_0*.texture")))

    # the very same sprite is there already
    src, root = build(f"{kind}_same", packed, {SPR: ASSETS[SPR], **SHEETS})
    p = plan_transfer(src, "Crew", Mod(root), TransferOptions())
    check("a sprite that is the same one already keeps its name", not p.sprite_renames)

    # the same .spr with another sheet is another sprite
    src, root = build(f"{kind}_sheet", packed, {SPR: ASSETS[SPR], **SHEETS, "unit_sprites/crew_001.texture": b"redrawn"})
    p = plan_transfer(src, "Crew", Mod(root), TransferOptions())
    check("the same sprite with a sheet redrawn counts as another one", SPR in p.sprite_renames)
    print()

print(f"{sum(ok)}/{len(ok)} checks passed")
sys.exit(0 if all(ok) else 1)
