"""Transfer a unit between mods from the command line (writes into the destination).

Usage:
  python transfer_cli.py --from "<mod path>" --to "<mod path>" --list
  python transfer_cli.py --from ... --to ... --unit "Unit Type" --dry-run   # plan only
  python transfer_cli.py --from ... --to ... --unit "Unit Type" --yes       # apply

The transfer is written DIRECTLY into the destination mod, exactly like the app:
every touched file is backed up under config/backups/<transfer id>/ first and the
run is recorded in config/transfers.json, so it can be undone from the app's Log. Nothing is written without --yes (or an interactive confirmation),
and --dry-run never writes at all.
"""
from __future__ import annotations

import argparse
import sys

from unittransfer.mod import Mod
from unittransfer.transfer import TransferOptions, plan_transfer, apply_transfer


def main():
    ap = argparse.ArgumentParser(
        description="Transfer an M2TW unit between mods (writes into the destination "
                    "mod, with backups + undo).")
    ap.add_argument("--from", dest="src", required=True, help="source mod folder")
    ap.add_argument("--to", dest="dest", required=True, help="destination mod folder")
    ap.add_argument("--unit", help="unit 'type' (display name) to transfer")
    ap.add_argument("--list", action="store_true", help="list source unit types and exit")
    ap.add_argument("--base", help="destination unit to use as stat/attribute base "
                                   "(also supplies the voice)")
    ap.add_argument("--on-conflict", dest="on_conflict", default="rename",
                    choices=("rename", "overwrite", "skip"),
                    help="what to do when the destination already has that unit type "
                         "(default: rename)")
    ap.add_argument("--replace", action="store_true",
                    help="shorthand for --on-conflict overwrite")
    ap.add_argument("--new-type", dest="new_type",
                    help="type name for the copy when renaming (default: '<unit> (copy)')")
    ap.add_argument("--new-dict", dest="new_dict",
                    help="dictionary key for the copy when renaming (default: '<dict>_copy')")
    ap.add_argument("--dry-run", action="store_true", help="plan only; write nothing")
    ap.add_argument("--yes", "-y", action="store_true",
                    help="apply without the confirmation prompt (for scripts)")
    args = ap.parse_args()

    if args.replace:
        if args.on_conflict not in ("rename", "overwrite"):
            ap.error("--replace conflicts with --on-conflict " + args.on_conflict)
        args.on_conflict = "overwrite"

    src, dest = Mod(args.src), Mod(args.dest)

    if args.list:
        for u in src.edu.units:
            print(u.type)
        return 0

    if not args.unit:
        ap.error("--unit is required (or use --list)")

    opts = TransferOptions(
        base_type=args.base or None,
        on_conflict=args.on_conflict,
        new_type=args.new_type or None,
        new_dictionary=args.new_dict or None,
        # the default voice source is the base unit; with no base there is no voice
        # to copy, and asking for one would only produce a warning
        sound_mode="base" if args.base else "none",
    )

    try:
        plan = plan_transfer(src, args.unit, dest, opts)
    except KeyError:
        print(f"unit {args.unit!r} not found in {src.name} (use --list to see the "
              "available types)", file=sys.stderr)
        return 2
    print(plan.summary())

    if plan.errors or plan.base_error or plan.option_error:
        return 2
    if args.dry_run:
        print("\n(dry run - nothing written)")
        return 0
    if plan.skipped:
        print("\n(nothing written)")
        return 0

    if not args.yes:
        print(f"\nThis writes into '{dest.name}' at {dest.root} (backed up, undoable).")
        try:
            if input("Apply? [y/N] ").strip().lower() not in ("y", "yes"):
                print("aborted - nothing written")
                return 1
        except EOFError:
            print("aborted - not interactive; pass --yes to apply", file=sys.stderr)
            return 1

    rec = apply_transfer(plan)
    print(f"\nApplied. Transfer id: {rec['id']}")
    print(f"Backups: {rec.get('backup_root', '(none)')}")
    print("Undo it from the app's Log, which lists this id.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
