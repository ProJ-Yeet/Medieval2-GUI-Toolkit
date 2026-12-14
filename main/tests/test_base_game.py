"""The base game, opened read only beside the mods.

Run:  python -m tests.test_base_game

What has to hold:

* the game's own packs name its files ``data/...``, a Kingdoms campaign's
  ``mods/<name>/data/...``, and a plain mod has no prefix;
* nothing can be written under the base game's ``data/`` once it is
  registered: every write through ``open`` (and so ``write_text`` and
  ``shutil.copy``) is refused with words that say how to change it instead;
  a mod beside it is written as before;
* on this install, if the game is set: the base game lists its units and
  building lines out of its packs, and a mod made from it would take the
  packed text files out with it.
"""
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tests import _tmp  # noqa: E402
from unittransfer import gamepack, modfork                       # noqa: E402

ok = []


def check(label, cond):
    ok.append(bool(cond))
    print(f"  [{'OK ' if cond else 'FAIL'}] {label}")


class Root:
    def __init__(self, root):
        self.root = root


tmp = Path(_tmp.mkdtemp(prefix="ut_basegame_"))
game = tmp / "Game"
for d in ("packs", "data", "mods/crusades/packs", "mods/crusades/data", "mods/Mine/data"):
    (game / d).mkdir(parents=True)

print("\n1) how each one's packs name its files")
check("the game: data/", gamepack.own_prefix(Root(game)) == "data/")
check("a Kingdoms campaign: mods/<name>/data/",
      gamepack.own_prefix(Root(game / "mods" / "crusades")) == "mods/crusades/data/")
check("a mod with no packs: none", gamepack.own_prefix(Root(game / "mods" / "Mine")) == "")

print("\n2) the base game's data/ refuses writes")
modfork.install_write_guard()
ro = str(game / "data").replace("\\", "/").lower() + "/"
modfork.READ_ONLY.append(ro)
try:
    for label, act in (("write_text", lambda: (game / "data" / "x.txt").write_text("x")),
                       ("open for append", lambda: open(game / "data" / "y.txt", "a").close()),
                       ("shutil.copy into it", lambda: shutil.copy(__file__, game / "data" / "z.py"))):
        try:
            act()
            refused, why = False, ""
        except modfork.ReadOnlyError as e:
            refused, why = True, str(e)
        check(f"{label} is refused", refused and not any((game / "data").iterdir()))
    check("  saying how to change it instead", "make a mod from it" in why)
    with open(__file__) as fh:
        check("reading is untouched", bool(fh.read(10)))
    (game / "mods" / "Mine" / "data" / "ok.txt").write_text("fine")
    check("a mod beside it is written as before", (game / "mods" / "Mine" / "data" / "ok.txt").read_text() == "fine")
finally:
    modfork.READ_ONLY.remove(ro)

print("\n2b) Settings' 'Let me edit the base game' lifts the lock")
from unittransfer import config                                   # noqa: E402
from unittransfer import server as _server                        # noqa: E402
real_load = config.load_settings
try:
    for editable in (False, True, False):
        config.load_settings = lambda e=editable: {"med2_root": str(game), "edit_base_game": e}
        reg = _server.Registry(tmp / "cache")
        reg.base_root()
        try:
            (game / "data" / "edit.txt").write_text("x")
            wrote = True
        except modfork.ReadOnlyError:
            wrote = False
        (game / "data" / "edit.txt").unlink(missing_ok=True)
        check(f"ticked={editable}: the base game's data/ {'takes' if editable else 'refuses'} a write",
              wrote == editable)
        check(f"  and it {'is' if editable else 'is not'} offered as a destination",
              reg.is_base("Game") and reg.base_locked() != editable)
finally:
    config.load_settings = real_load
    modfork.READ_ONLY[:] = [p for p in modfork.READ_ONLY if p != ro]

print("\n3) this install's base game")
real = config.get_med2_root()
if not real or not (Path(real) / "packs").is_dir():
    print("  (skipped: no packed install is set)")
else:
    from unittransfer.mod import Mod                              # noqa: E402
    base = Mod(Path(real))
    check("its units are read out of its packs", len(base.edu.units) > 300)
    check("  and its building lines", len(base.edb.lines) > 40 if hasattr(base.edb, "lines")
          else bool(base.edb))
    check("  and the cultures its buildings are drawn for", "northern_european" in base.cultures)
    p = modfork.plan(Path(real), "ut_never_made", game=True)
    check("a mod made from it takes the packed text out too",
          p["packed_files"] > 100 and not (Path(real) / "mods" / "ut_never_made").exists())

    print("\n4) the rest of a unit, out of the packs too")
    units = base.edu.units
    cards = sum(1 for u in units if base.find_unit_card(u))
    infos = sum(1 for u in units if base.find_unit_info(u))
    check(f"its unit cards ({cards} of {len(units)})", cards > 380)
    check(f"  and its info cards ({infos} of {len(units)})", infos > 380)
    knights = base.edu.by_type().get("Mailed Knights")
    card = base.find_unit_card(knights) if knights else None
    check("  a card found is a real .tga on disk", card is not None and card.is_file()
          and card.stat().st_size > 1000)
    check("its mounts (vanilla has 11)", len(base.mount_file.mounts) >= 11)
    check("its projectiles", len(base.projectile_file.projectiles) > 50)
    check("its siege engines", len(base.engine_file.engines) > 10)
    check("  and the mounted ones", len(base.mounted_engine_file.engines) > 0)
    check("its strategy-map models", len(base.strat_models.entries) > 50)
    check("the effect sets its projectiles name", len(base.effect_sets) > 50)
    camp = Path(real) / "mods" / "americas"
    if (camp / "packs").is_dir():
        am = Mod(camp)
        n = sum(1 for u in am.edu.units if am.find_unit_card(u))
        check(f"a Kingdoms campaign's cards, its own and the game's ({n} of {len(am.edu.units)})",
              n > len(am.edu.units) // 2)
        check("  and its mounts", len(am.mount_file.mounts) >= 5)

    crus, teut = Path(real) / "mods" / "crusades", Path(real) / "mods" / "teutonic"
    if (crus / "packs").is_dir() and (teut / "packs").is_dir():
        print("\n5) a Kingdoms campaign's own packed effects and sprites")
        from unittransfer import effects                          # noqa: E402
        from unittransfer.transfer import plan_transfer, TransferOptions  # noqa: E402
        src, dst = Mod(crus), Mod(teut)
        sidx = effects.index(src.data)
        fire = sidx.set_of("greek_fire_set")
        check("Crusades' greek_fire_set is read out of its own packs",
              bool(fire) and fire[0].rel == "descr_flaming_projectiles.txt")
        blocks, missing = effects.resolve(sidx, ["greek_fire_set", "greek_fire_man_impact_set"])
        check("  with the effects it lists, ready to carry", len(blocks) > 3 and not missing)
        check("Teutonic's own copy is seen too, so it is not carried twice",
              bool(effects.index(dst.data).set_of("greek_fire_set")))
        plan = plan_transfer(src, "Greek Firethrower", dst, TransferOptions(import_effects=True))
        rels = {r.lower() for _a, r in plan.asset_files}
        for stem in ("byzantium_greek_firethrower_sprite", "byzantium_greek_firethrower_ug1_sprite"):
            check(f"the packed {stem}.spr brings its sheets",
                  f"unit_sprites/{stem}_000.texture" in rels)

    skel = Path(real) / "data" / "animations" / "skeletons.idx"
    if skel.is_file():
        print("\n6) a mod with no animation pack plays the base game's")
        from unittransfer import animpack                         # noqa: E402
        g2 = tmp / "Game2"
        (g2 / "data" / "animations").mkdir(parents=True)
        for n in ("skeletons.idx", "skeletons.dat"):
            shutil.copy2(skel.parent / n, g2 / "data" / "animations" / n)
        bare = g2 / "mods" / "nopack" / "data"
        bare.mkdir(parents=True)
        k = animpack.known_skeletons(bare)
        check(f"its skeletons are the base game's pack ({len(k)})",
              k.source == "pack" and len(k) > 100 and "MTW2_Spear" in k)
        check("  so a skeleton only Crusades has is not there, whatever its modeldb names",
              "MTW2_Flamethrower" not in k)
        if (crus / "packs").is_dir():
            # kirsi's case: the Firethrower's models already in the destination,
            # byte for byte, and no skeleton to play them
            for rel in ("export_descr_unit.txt", "text/export_units.txt",
                        "unit_models/battle_models.modeldb", "descr_mount.txt"):
                got, _w = gamepack.lookup(rel, Mod(crus))
                (bare / rel).parent.mkdir(parents=True, exist_ok=True)
                if got is not None:              # Crusades keeps no export_units.txt
                    shutil.copy2(got, bare / rel)
            plan = plan_transfer(Mod(crus), "Greek Firethrower", Mod(bare.parent),
                                 TransferOptions(bring_animations=False))
            check("a model reused as it is is still held against the skeletons",
                  all(a.action == "reuse_identical" for a in plan.model_actions)
                  and "MTW2_Flamethrower" in plan.missing_skeletons)

        # it transfers into the files the Crusades step above copied in
        if (teut / "packs").is_dir() and (crus / "packs").is_dir():
            print("\n7) a mod with no faction file has the base game's factions")
            from unittransfer import factions as fac              # noqa: E402
            got, _w = gamepack.lookup("descr_sm_factions.txt", root=Path(real))
            shutil.copy2(got, g2 / "data" / "descr_sm_factions.txt")
            have = fac.faction_cultures(Mod(bare.parent))
            check(f"read from the base game ({len(have)} factions)",
                  "england" in have and "teutonic_order" not in have)
            # kirsi on a friend's M2EX: "Invalid ownership type 'teutonic_order'
            # found in unit 'Prussian Archers'", the load stopped there
            plan = plan_transfer(Mod(teut), "Prussian Archers", Mod(bare.parent),
                                 TransferOptions(bring_animations=False))
            check("Prussian Archers come without teutonic_order",
                  "teutonic_order" in plan.factions_dropped.get("ownership", []))
            plan = plan_transfer(Mod(teut), "EE Ballista", Mod(bare.parent),
                                 TransferOptions(bring_animations=False))
            gone = {f.lower() for fs in plan.factions_dropped.values() for f in fs}
            check("  a culture in ownership is kept (the stock engines are owned that way)",
                  "eastern_european" not in gone)

        if (crus / "packs").is_dir():
            print("\n8) a siege engine's files out of the source's packs")
            # kirsi on M2EX: "Unable to open reference points file,
            # data/siege_engines/mangonel.modelReferencePoints"
            want = {"siege_engines/mangonel.modelreferencepoints",
                    "siege_engines/bonemaps/mangonel.xml"}
            plan = plan_transfer(Mod(crus), "Greek Mangonel", Mod(bare.parent),
                                 TransferOptions(bring_animations=False))
            rels = {r.lower() for _a, r in plan.asset_files}
            check("a new engine brings its reference points and bone maps",
                  [a for _n, a, _d in plan.engine_actions] == ["add"] and want <= rels)
            got, _w = gamepack.lookup("descr_engines.txt", Mod(crus))
            shutil.copy2(got, bare / "descr_engines.txt")
            plan = plan_transfer(Mod(crus), "Greek Mangonel", Mod(bare.parent),
                                 TransferOptions(bring_animations=False))
            rels = {r.lower() for _a, r in plan.asset_files}
            check("  and a reused one still brings the files the destination lacks",
                  [a for _n, a, _d in plan.engine_actions] == ["reuse"] and want <= rels)

print(f"\n{sum(ok)}/{len(ok)} passed")
sys.exit(0 if all(ok) else 1)
