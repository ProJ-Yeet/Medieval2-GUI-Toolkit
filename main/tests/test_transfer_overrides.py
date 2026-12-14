"""Regression coverage for transfer dependency planning after EDU edits.

    python -m tests.test_transfer_overrides
"""
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from types import SimpleNamespace

from unittransfer.transfer import (TransferOptions, TransferPlan, _build_unit_block,
                                   _effective_projectiles,
                                   plan_transfer)
from unittransfer.mod import Mod


def test_projectile_override_replaces_source_projectile_dependency():
    unit = SimpleNamespace(stat_pri=["10", "5", "initial_arrow"],
                           stat_sec=["0", "0", "no"])
    opts = TransferOptions(field_overrides={
        "stat_pri": "10, 5, edited_arrow, 100, missile, missile",
    })

    assert _effective_projectiles(unit, opts, has_base=False) == ["edited_arrow"]


def test_base_projectile_dependency_only_comes_from_overridden_stat():
    unit = SimpleNamespace(stat_pri=["10", "5", "initial_arrow"],
                           stat_sec=["0", "0", "no"])
    opts = TransferOptions(field_overrides={
        "stat_pri": "10, 5, edited_arrow, 100, missile, missile",
    })

    assert _effective_projectiles(unit, opts, has_base=True) == ["edited_arrow"]


def test_clearing_era_ownership_removes_the_era_lines():
    raw = (
        "type             test_unit\n"
        "dictionary       test_unit\n"
        "ownership        england\n"
        "era 1            england\n"
        "era 2            france\n"
    )
    unit = SimpleNamespace(raw=raw, dictionary="test_unit")
    plan = TransferPlan(unit_type="test_unit", dictionary="test_unit", source=None,
                        dest=None, options=TransferOptions(field_overrides={
                            "era 1": "", "era 2": "   ",
                        }))

    block = _build_unit_block(plan, unit)

    assert "era 1" not in block
    assert "era 2" not in block


def test_dependency_renames_are_preserved_after_field_overrides():
    raw = (
        "type             test_unit\n"
        "dictionary       test_unit\n"
        "mount            old_mount\n"
        "stat_pri         10, 5, old_arrow, 100, missile, missile\n"
    )
    unit = SimpleNamespace(raw=raw, dictionary="test_unit")
    plan = TransferPlan(
        unit_type="test_unit", dictionary="test_unit", source=None, dest=None,
        options=TransferOptions(field_overrides={
            "mount": "edited_mount",
            "stat_pri": "10, 5, edited_arrow, 100, missile, missile",
        }),
        mount_rename=("edited_mount", "edited_mount_source"),
        projectile_renames={"edited_arrow": "edited_arrow_source"},
    )

    block = _build_unit_block(plan, unit)

    assert "mount            edited_mount_source" in block
    assert "edited_arrow_source" in block


def test_typed_type_and_dictionary_are_the_names_the_transfer_writes():
    # report #18: the EDU said the typed dictionary while the name text and the
    # cards went under the rename field's, so the game found no name for it
    with tempfile.TemporaryDirectory(prefix="ut_typed_") as tmp:
        src = _mod(Path(tmp) / "src", "Rangers", "rangers")
        dst = _mod(Path(tmp) / "dst", "Rangers", "rangers")
        opts = TransferOptions(on_conflict="rename", new_type="Rangers (copy)",
                               new_dictionary="rangers_copy",
                               field_overrides={"dictionary": "rangers_arnor"})

        plan = plan_transfer(src, "Rangers", dst, opts)
        block = _build_unit_block(plan, src.edu.by_type()["Rangers"])

        assert (plan.resolved_type, plan.resolved_dict) == ("Rangers (copy)", "rangers_arnor")
        assert "rangers_arnor" in block and "rangers_copy" not in block

        opts = TransferOptions(field_overrides={"type": "Arnor Rangers",
                                                "dictionary": "rangers_arnor"})
        plan = plan_transfer(src, "Rangers", dst, opts)
        block = _build_unit_block(plan, src.edu.by_type()["Rangers"])

        assert (plan.resolved_type, plan.resolved_dict) == ("Arnor Rangers", "rangers_arnor")
        assert "Arnor Rangers" in block and not plan.unit_conflict

        # a typed name the destination already uses is renamed, in the block too
        opts = TransferOptions(field_overrides={"type": "Rangers",
                                                "dictionary": "rangers"})
        plan = plan_transfer(src, "Rangers", dst, opts)
        block = _build_unit_block(plan, src.edu.by_type()["Rangers"])

        assert (plan.resolved_type, plan.resolved_dict) == ("Rangers 2", "rangers_2")
        assert "Rangers 2" in block and "rangers_2" in block


#: a battle-models file holding only the blank entry every one starts with
MODELDB = "22 serialization::archive 3 0 0 0 0 1 0 0\n5 blank " + " ".join(["0"] * 39) + "\n"


def _mod(root: Path, unit: str, dictionary: str) -> Mod:
    data = root / "data"
    (data / "unit_models").mkdir(parents=True)
    (data / "export_descr_unit.txt").write_text(
        f"type             {unit}\ndictionary       {dictionary}\n"
        "category         infantry\nclass            light\nownership        england\n")
    (data / "unit_models" / "battle_models.modeldb").write_text(MODELDB, encoding="latin-1")
    return Mod(root)


if __name__ == "__main__":
    # the suite runner runs a module, not pytest: call each check and count
    tests = [(n, f) for n, f in sorted(globals().items()) if n.startswith("test_") and callable(f)]
    failed = 0
    for n, f in tests:
        try:
            f(); print(f"  [OK ] {n}")
        except AssertionError as e:
            failed += 1; print(f"  [FAIL] {n} {e}")
    print(f"\n{len(tests) - failed}/{len(tests)} checks passed")
    sys.exit(1 if failed else 0)
