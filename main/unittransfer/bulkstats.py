"""The Unit Editor's bulk stats (2026-12-09, beside Unit Sheets' mass edit).

The units ticked in the editor's grid, one or more numeric stats each set to,
raised by, multiplied by or moved by a percent of a value, and written
straight into the EDU (or the EOP file a unit lives in) as one Log entry with
Undo. The stats are Unit Sheets' columns (``sheet_ops.FIELDS``) read and
written by the same rules, so a stat means one thing on both screens; the
sheets stage a draft first, this writes when the preview is accepted.
"""
from __future__ import annotations

import math
from typing import Dict, List, Tuple

from . import i18n as _i18n
from . import sheet_native, sheet_ops
from . import unit_sheets as sheets
from .mod import Mod

OPS = ("set", "add", "multiply", "percent")
#: the stats offered: every numeric sheet column
STATS = [c for c, (_k, _i, kind, _v) in sheet_ops.FIELDS.items() if kind in ("int", "number")]
#: the columns sheet_ops.typed lets go below 0
NEGATIVE_OK = {"morale", "scrub", "sand", "forest", "snow", "recruit_priority"}


class BulkError(ValueError):
    """A bulk change refused, in words for the person."""


def _new_value(column: str, current, op: str, value: float):
    if op == "set":
        out = value
    elif op == "add":
        out = current + value
    elif op == "multiply":
        out = current * value
    else:                                   # percent: 10 is +10 %, -25 is -25 %
        out = current * (1 + value / 100.0)
    if column not in NEGATIVE_OK:
        out = max(0, out)
    if sheet_ops.FIELDS[column][2] == "int":
        out = int(math.floor(out + 0.5))     # half up, not Python's half to even
    else:
        out = round(out, 4)
    return out


def draft(mod, types: List[str], ops: List[dict]) -> Tuple[Dict[str, dict], List[dict], List[dict]]:
    """``types`` with ``ops`` made: (draft, rows, skipped). Each op is
    ``{"stat": column, "op": one of OPS, "value": number}``, made in order,
    so two on one stat compound. A unit without the stat (no ``stat_sec``
    for a secondary attack) is skipped and said so, never given one."""
    if not types:
        raise BulkError(_i18n.msg("eng.bulkstats.no_units", "tick at least one unit"))
    if not ops:
        raise BulkError(_i18n.msg("eng.bulkstats.no_ops", "add at least one change"))
    for o in ops:
        if o.get("stat") not in STATS:
            raise BulkError(_i18n.msg("eng.bulkstats.bad_stat", "{stat} is not a numeric stat", stat=repr(o.get("stat"))))
        if o.get("op") not in OPS:
            raise BulkError(_i18n.msg("eng.bulkstats.bad_op", "{op} is not set, add, multiply or percent", op=repr(o.get("op"))))
        try:
            o["value"] = float(o.get("value"))
        except (TypeError, ValueError):
            o["value"] = float("nan")
        if not math.isfinite(o["value"]):
            raise BulkError(_i18n.msg("eng.bulkstats.bad_value", "{stat}: the value is not a number", stat=o["stat"]))
    units = sheets.live_units(mod)
    out: Dict[str, dict] = {}
    rows: List[dict] = []
    skipped: List[dict] = []
    for t in types:
        if t not in units:
            raise BulkError(_i18n.msg("eng.sheets.native_unit_absent", "Staged unit {unit} is absent from the mod", unit=t))
        fields = sheets.fields_of(units[t])
        cols: Dict[str, object] = {}
        for o in ops:
            col = o["stat"]
            before = cols.get(col, sheet_ops.value_of(fields, sheet_ops.FIELDS[col]))
            if before is None:
                skipped.append({"unit": t, "stat": col})
                continue
            cols[col] = _new_value(col, before, o["op"], o["value"])
        for col, after in cols.items():
            was = sheet_ops.value_of(fields, sheet_ops.FIELDS[col])
            if after != was:
                rows.append({"unit": t, "stat": col, "before": was, "after": after})
        cols = {c: v for c, v in cols.items() if v != sheet_ops.value_of(fields, sheet_ops.FIELDS[c])}
        if cols:
            out[t] = cols
    return out, rows, skipped


def _planned(mod, types, ops):
    fresh = Mod(mod.root)
    d, rows, skipped = draft(fresh, list(types), [dict(o) for o in ops])
    planned = sheet_native.plan_draft(fresh, d, stamp="bulkstats")
    planned[3].update({"rows": rows, "skipped": skipped})
    return planned


def plan(mod, types, ops) -> dict:
    """What a bulk change would write, written nowhere: the rows, the units
    skipped, the files' diffs and the token apply needs."""
    return _planned(mod, types, ops)[3]


def apply(mod, types, ops, token: str) -> dict:
    """The change planned with ``token``, written: one Log entry with Undo."""
    planned = _planned(mod, types, ops)
    return sheet_native.apply_plan(planned, token,
                                   _i18n.msgN("eng.bulkstats.log_line", planned[3]["units"],
                                               "Bulk stats: {count} unit", "Bulk stats: {count} units"),
                                   "bulk-stats")
