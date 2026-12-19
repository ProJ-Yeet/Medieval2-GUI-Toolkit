"""A mount with no skin for the unit's owner is given one, and the plan says so.

Reported on SSHIM: "i'm only provided the english mount despite requesting the
lithuanian mount". Its Dievas Guard are Lithuania's alone and ride a horse whose
battle model lists nineteen factions' skins and not Lithuania's, so the first
one, England's, was what showed and what was written. Made-up mods of the same
shape, then SSHIM itself where it is installed.

    python -m tests.test_mount_owner_skin
"""
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tests import _realmod, _tmp  # noqa: E402
from unittransfer import config, modeldb  # noqa: E402
from unittransfer.mod import Mod  # noqa: E402
from unittransfer.transfer import TransferOptions, apply_transfer, plan_transfer, undo  # noqa: E402

ok = []


def check(label, cond):
    ok.append(bool(cond))
    print(f"  [{'OK ' if cond else 'FAIL'}] {label}")


tmp = Path(_tmp.mkdtemp(prefix="ut_mskin_"))
game = _realmod.game(required=False)
cfg = tmp / "cfg"
cfg.mkdir()
config.CONFIG_DIR = cfg; config.BACKUP_DIR = cfg / "backups"
config.SETTINGS_PATH = cfg / "settings.json"; config.LOG_PATH = cfg / "transfers.json"

print("1) a record added to an entry's text")
s = lambda v: f"{len(v)} {v}"  # noqa: E731


def entry_text(name, skins, attach=()):
    recs = lambda rows: "".join(f"\n{s(f)}\n{s(t)}\n{s('n.texture')}\n{s('x.spr')}" for f, t in rows)  # noqa: E731
    return (f"{s(name)}\n1 1\n{s('unit_models/h.mesh')} 6400\n{len(skins)}{recs(skins)}"
            f"\n{len(attach)}{recs(attach)}\n1\n{s('None')}\n{s('fs_horse')} 0\n0\n0\n-1 0 0 0 0 0 0\n")


raw = entry_text("mount_a", [("england", "e.texture"), ("merc", "m.texture")])
T = modeldb.Texture
out = modeldb.add_texture_record(raw, "lithuania", T("lithuania", "l.texture", "ln.texture", ""))
e = modeldb.parse_entry_text(out)
check("the record is last, with the files given",
      [(t.faction, t.texture, t.normal, t.sprite) for t in e.main_textures][-1]
      == ("lithuania", "l.texture", "ln.texture", "") and len(e.main_textures) == 3)
check("an empty attachment group stays empty", e.attach_textures == [])
check("a faction that has one is left alone",
      modeldb.add_texture_record(raw, "england", T("x", "l.texture", "n", "")) == raw)
both = entry_text("mount_a", [("england", "e.texture")], [("england", "a.texture")])
e = modeldb.parse_entry_text(modeldb.add_texture_record(
    both, "lithuania", T("z", "l.texture", "n", "s"), T("z", "la.texture", "n", "")))
check("a filled attachment group gets its own",
      [t.texture for t in e.attach_textures] == ["a.texture", "la.texture"]
      and [t.texture for t in e.main_textures] == ["e.texture", "l.texture"])

SSHIM = game / "mods" / "SSHIM"
if not (SSHIM / "data" / "export_descr_unit.txt").is_file():
    print("  [skip] the rest needs SSHIM installed")
else:
    print("\n2) SSHIM's Dievas Guard into a mod that has Lithuania and not their horse")
    UNIT, MOUNT = "Dievas Guard", "mount_royal_marka"
    root = tmp / "Dest"
    for rel in ("export_descr_unit.txt", "text/export_units.txt", "descr_mount.txt",
                "unit_models/battle_models.modeldb", "descr_sm_factions.txt"):
        (root / "data" / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(SSHIM / "data" / rel, root / "data" / rel)
    src = Mod(SSHIM)

    print("   the same mod on both sides: its horse is reused")
    plan = plan_transfer(src, UNIT, Mod(root), TransferOptions())
    check("the row says the entry is left as it is",
          [(r["owner"], r["reused"]) for r in plan.mount_skin_rows] == [("lithuania", True)])
    check("and a warning does", any("MOUNT SKIN" in str(w) for w in plan.warnings))

    db = root / "data" / "unit_models" / "battle_models.modeldb"
    parsed = modeldb.parse_file(db)
    parsed.entries = [e for e in parsed.entries if e.name.lower() != MOUNT]
    parsed.write(db)
    before = db.read_bytes()

    def horse(p):
        return {t.faction: t.texture.rsplit("/", 1)[-1]
                for n, e in p.add_entries if n == MOUNT for t in e.main_textures}

    for own_only in (False, True):
        plan = plan_transfer(src, UNIT, Mod(root), TransferOptions(own_skins_only=own_only))
        check(f"own_skins_only={own_only}: Lithuania's own skin, off the barded horse",
              horse(plan).get("lithuania") == "ga_marka_lituan.texture")
        check("  the others' are " + ("left out" if own_only else "kept"),
              ("england" in horse(plan)) != own_only)
        check("  its file is copied",
              any(rel.endswith("ga_marka_lituan.texture") for _a, rel in plan.asset_files))
    row = plan.mount_skin_rows[0]
    check("one row, the mount's own skins among its choices", len(plan.mount_skin_rows) == 1
          and {"mount_royal_marka|england", "mount_barded_marka|lithuania"} <= {c["key"] for c in row["choices"]})
    check("the warning names the owner", any("MOUNT SKIN" in str(w) and "lithuania" in str(w) for w in plan.warnings))

    plan = plan_transfer(src, UNIT, Mod(root), TransferOptions(
        mount_skins={"lithuania": "mount_royal_marka|poland"}))
    check("a pick wins", horse(plan).get("lithuania") == "ga_marka_poland.texture")
    plan = plan_transfer(src, UNIT, Mod(root), TransferOptions(mount_skins={"lithuania": "nope|x"}))
    check("one that is not offered is the proposal", horse(plan).get("lithuania") == "ga_marka_lituan.texture")

    rec = apply_transfer(plan)
    e = modeldb.parse_file(db).get(MOUNT)
    t = next(t for t in e.main_textures if t.faction == "lithuania")
    check("applied: the record is in the file and its texture on disk",
          (root / "data" / t.texture).is_file() and t.texture.endswith("ga_marka_lituan.texture"))
    again = plan_transfer(src, UNIT, Mod(root), TransferOptions())
    check("a second unit on that horse reuses it",
          any(a.source_name == MOUNT and a.action == "reuse_identical" for a in again.model_actions))
    check("  with nothing left to say", not again.mount_skin_rows)
    undo(rec["id"])
    check("undone byte for byte", db.read_bytes() == before)

    print("\n3) units with nothing to choose")
    check("Lithuanian Cavalry: no row",
          not plan_transfer(src, "Lithuanian Cavalry", Mod(root), TransferOptions()).mount_skin_rows)
    parsed = modeldb.parse_file(db)
    parsed.entries = [e for e in parsed.entries if e.name.lower() != "mount_santiago_marka"]
    parsed.write(db)
    plan = plan_transfer(src, "Knights of Santiago", Mod(root), TransferOptions())
    check("Knights of Santiago: one sheet, given to all sixteen owners",
          len(plan.mount_skin_rows) == 16 and {r["skin"] for r in plan.mount_skin_rows} == {"mount_santiago_marka|merc"}
          and all(len(r["choices"]) == 1 for r in plan.mount_skin_rows))
    check("  in one warning", sum("MOUNT SKIN" in str(w) for w in plan.warnings) == 1)

shutil.rmtree(tmp, ignore_errors=True)
print(f"\n{sum(ok)}/{len(ok)} checks passed")
print("ALL PASSED" if all(ok) else "SOME FAILED")
sys.exit(0 if all(ok) else 1)
