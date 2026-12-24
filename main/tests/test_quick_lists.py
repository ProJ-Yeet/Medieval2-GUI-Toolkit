"""The shortcuts the big lists take answer what the long way does, and none of them
holds on to a file that has changed (2026-12-25)."""
import json
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from tests import _pack, _realmod                                 # noqa: E402
from tests._tmp import mkdtemp                                    # noqa: E402
from unittransfer import bmdb, buildings, edit, gamepack, i18n    # noqa: E402
from unittransfer.mod import Mod                                  # noqa: E402

ok = []


def check(label, cond):
    ok.append(bool(cond))
    print(f"  [{'OK ' if cond else 'FAIL'}] {label}")


tmp = Path(mkdtemp(prefix="ut_quick_"))

print("== a model's folder ==")
for root in _realmod.installed():
    try:
        entries = Mod(root).model_view.entries
    except Exception as e:                                        # noqa: BLE001 - not a mod with models
        print(f"  SKIPPED part: {root.name}: {type(e).__name__}")
        continue
    wrong = [e.name for e in entries if edit.folder_base(e) != edit.folder_info(e)["base"]]
    check(f"{root.name}: the same for all {len(entries)} models", not wrong)

print("\n== the archives ==")
game = tmp / "game"
(game / "packs").mkdir(parents=True)
_pack.write_pack(game / "packs" / "a.pack", {"data/one.txt": b"1"})
looks, real = [], gamepack.pack_paths
gamepack.pack_paths = lambda root: looks.append(root) or real(root)
first = gamepack.packs(game)
for _ in range(500):
    gamepack.packs(game)
check("500 questions in a row look at the folder once", len(looks) == 1 and len(first) == 1)
_pack.write_pack(game / "packs" / "b.pack", {"data/two.txt": b"2"})
time.sleep(gamepack.RECHECK_SECONDS + 0.1)
check("an archive put there is found on the next look",
      gamepack.find_in_packs("two.txt", game) is not None and len(gamepack.packs(game)) == 2)
gamepack.pack_paths = real

print("\n== the models a script names ==")
script = tmp / "campaign_script.txt"
script.write_text("change_battle_model turks leader one\n", encoding="utf-8")
check("read", bmdb._models_named_in(script) == ["one"])
script.write_text("change_battle_model turks leader two\n; change_battle_model turks leader old\n", encoding="utf-8")
check("and read again once it changes, comments left out", bmdb._models_named_in(script) == ["two"])
script.unlink()
check("a script that is gone names nothing", bmdb._models_named_in(script) == [])

print("\n== building pictures ==")
art = tmp / "buildings"
art.mkdir()
with buildings.one_look():
    check("no picture yet", buildings._lookup(art, "x") is None)
    (art / "x.tga").write_bytes(b"1")
    check("one list keeps to what it saw", buildings._lookup(art, "x") is None)
    with buildings.one_look():
        check("a list inside it looks for itself", buildings._lookup(art, "x") is not None)
    check("and leaves the outer one as it was", buildings._lookup(art, "x") is None)
check("the next question sees the new picture", buildings._lookup(art, "x") is not None)

print("\n== the languages offered ==")
cat = tmp / "xx.json"
cat.write_text(json.dumps({"_meta": {"status": "draft"}}), encoding="utf-8")
check("a catalogue's status", i18n._meta_of(cat)["status"] == "draft")
cat.write_text(json.dumps({"_meta": {"status": "reviewed"}, "a": "b"}), encoding="utf-8")
os.utime(cat)
check("and its new one after a change", i18n._meta_of(cat)["status"] == "reviewed")

print(f"\n{sum(ok)}/{len(ok)} checks - {'ALL PASSED' if all(ok) else 'SOME FAILED'}")
sys.exit(0 if all(ok) else 1)
