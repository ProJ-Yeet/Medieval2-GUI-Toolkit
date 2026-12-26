"""The Unit Editor's bulk stats (2026-12-09, beside Unit Sheets' mass edit).

The units ticked in the editor's grid, one or more changes made to each and
written straight into the EDU (or the EOP file a unit lives in) as one Log
entry with Undo:

* a numeric stat set to, raised by, multiplied by or moved by a percent of a
  value;
* a value added to or removed from a list (``attributes`` and the two weapons'
  attributes);
* discipline, training or a formation word set to one of the known values.

The stats are Unit Sheets' columns (``sheet_ops.FIELDS``) read and written by
the same rules, so a stat means one thing on both screens; the sheets stage a
draft first, this writes when the preview is accepted. Charge distance and the
two formation words are this screen's own: adding them to ``FIELDS`` would
change what Unit Sheets export (docs/SHEET_INTERCHANGE.md).
"""
from __future__ import annotations

import math
from typing import Dict, List, Tuple

from . import i18n as _i18n
from . import sheet_native, sheet_ops, vocab
from . import unit_sheets as sheets
from .mod import Mod

OPS = ("set", "add", "multiply", "percent")
LIST_OPS = ("add", "remove")
CHARGE_DIST = "charge_dist"
FIELDS = dict(sheet_ops.FIELDS, **{CHARGE_DIST: ("stat_charge_dist", None, "int", "base")})
#: the numeric stats offered: every numeric sheet column, and charge distance
STATS = [c for c, (_k, _i, kind, _v) in FIELDS.items() if kind in ("int", "number")]
#: the list columns, with the weapon line a weapon's list belongs to
LISTS = {"attributes": None, "pri_attributes": "stat_pri", "sec_attributes": "stat_sec"}
#: the word columns; "" takes the second formation word away
WORDS = ("formation_shape", "formation_special", "discipline", "training")
#: the columns sheet_ops.typed lets go below 0
NEGATIVE_OK = {"morale", "scrub", "sand", "forest", "snow", "recruit_priority"}


class BulkError(ValueError):
    """A bulk change refused, in words for the person."""


def choices(mod=None) -> dict:
    """What the dialog offers: the stats, the operations, and for each list and
    word column its known values - the engine's own and those ``mod`` uses."""
    units = mod.edu.units if mod else []
    def known(base, used):
        seen = dict.fromkeys(base)
        seen.update(dict.fromkeys(sorted({v for v in used if v and v != "no"} - set(seen))))
        return list(seen)
    used, own = [w for u in units for w in u.formations], vocab.fixed(mod)
    return {
        "stats": STATS + list(LISTS) + list(WORDS), "ops": list(OPS), "list_ops": list(LIST_OPS),
        "lists": {
            "attributes": known(own["unit_attr"] + own["ai_attr"], (a for u in units for a in u.attributes)),
            "pri_attributes": known(own["weapon_attr"], (a for u in units for a in u.stat_pri_attr)),
            "sec_attributes": known(own["weapon_attr"], (a for u in units for a in u.stat_sec_attr)),
        },
        "words": {
            "formation_shape": list(vocab.FORMATION_MAIN),
            "formation_special": [""] + known(
                [v for v in own["formation_special"] if v],
                (w for w in used if w not in vocab.FORMATION_MAIN)),
            "discipline": list(own["discipline"]),
            "training": list(vocab.TRAINING),
        },
    }


def _words(fields) -> Tuple[List[str], Dict[str, int]]:
    """The formation line's parts, and where its shape and special words are."""
    parts = fields.get("formation", "").split(",")
    at: Dict[str, int] = {}
    for i in range(5, len(parts)):
        word = parts[i].strip()
        if word:
            at.setdefault("formation_shape" if word in vocab.FORMATION_MAIN else "formation_special", i)
    return parts, at


def _current(fields, column):
    """The unit's value in ``column``, or None when it has nowhere to hold one."""
    if column.startswith("formation_"):
        parts, at = _words(fields)
        if len(parts) < 6:
            return None
        return parts[at[column]].strip() if column in at else ""
    value = sheet_ops.value_of(fields, FIELDS[column])
    if value is None and column in LISTS:
        return []
    return value


def _field_changes(unit, columns):
    """``sheet_ops.field_changes``, with this screen's own columns made too."""
    own = {c: v for c, v in columns.items() if c == CHARGE_DIST or c.startswith("formation_")}
    changed, removals = sheet_ops.field_changes(unit, {c: v for c, v in columns.items() if c not in own})
    fields = sheets.fields_of(unit)
    if CHARGE_DIST in own:
        # a unit without the line gets it in its usual place (edu.add_field)
        changed["stat_charge_dist"] = str(own.pop(CHARGE_DIST))
    for column, word in own.items():
        parts, at = _words(fields)
        i = at.get(column)
        if i is None:
            while not parts[-1].strip():
                del parts[-1]
            parts[-1] = parts[-1].rstrip()
            parts.append(" " + word)
        elif word:
            old = parts[i]
            parts[i] = old[:len(old) - len(old.lstrip())] + word + old[len(old.rstrip()):]
        else:
            del parts[i]
        fields["formation"] = changed["formation"] = ",".join(parts).rstrip(" \t,")
    return changed, removals


def _why_not(fields, column, op):
    """Why ``op`` cannot be made to this unit, or None."""
    weapon = LISTS.get(column)
    if weapon:
        parts = fields.get(weapon, "").split(",")
        if len(parts) <= 5 or parts[5].strip() == "no":
            return (_i18n.msg("eng.bulkstats.no_primary", "no primary weapon") if weapon == "stat_pri"
                    else _i18n.msg("eng.bulkstats.no_secondary", "no secondary weapon"))
    current = _current(fields, column)
    if column == CHARGE_DIST and current is None and op == "set":
        return None
    if current is None or (column in STATS and op != "set" and isinstance(current, str)):
        return _i18n.msg("eng.bulkstats.no_value", "the unit has no such value")
    return None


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
    if FIELDS[column][2] == "int":
        out = int(math.floor(out + 0.5))     # half up, not Python's half to even
    else:
        out = round(out, 4)
    return out


def draft(mod, types: List[str], ops: List[dict]) -> Tuple[Dict[str, dict], List[dict], List[dict]]:
    """``types`` with ``ops`` made: (draft, rows, skipped). Each op is
    ``{"stat": column, "op": ..., "value": ...}`` - a number with one of OPS
    for a stat, a known value with one of LIST_OPS for a list, or with "set"
    for a word - made in order, so two on one stat compound. A unit a change
    cannot be made to (no ``stat_sec`` for a secondary attack) or would not
    alter is listed in ``skipped`` with the reason."""
    if not types:
        raise BulkError(_i18n.msg("eng.bulkstats.no_units", "tick at least one unit"))
    if not ops:
        raise BulkError(_i18n.msg("eng.bulkstats.no_ops", "add at least one change"))
    known = choices(mod)
    for o in ops:
        stat = o.get("stat")
        if stat not in known["stats"]:
            raise BulkError(_i18n.msg("eng.bulkstats.bad_stat", "{stat} is not a stat bulk change knows", stat=repr(stat)))
        if stat in LISTS:
            if o.get("op") not in LIST_OPS:
                raise BulkError(_i18n.msg("eng.bulkstats.bad_list_op", "{op} is not add or remove", op=repr(o.get("op"))))
        elif stat in WORDS:
            if o.get("op") != "set":
                raise BulkError(_i18n.msg("eng.bulkstats.word_op", "{stat} can only be set", stat=stat))
        elif o.get("op") not in OPS:
            raise BulkError(_i18n.msg("eng.bulkstats.bad_op", "{op} is not set, add, multiply or percent", op=repr(o.get("op"))))
        if stat in LISTS or stat in WORDS:
            if o.get("value") not in known["lists" if stat in LISTS else "words"][stat]:
                raise BulkError(_i18n.msg("eng.bulkstats.bad_choice", "{stat}: {value} is not one of the known values",
                                          stat=stat, value=repr(o.get("value"))))
            continue
        try:
            o["value"] = float(o.get("value"))
        except (TypeError, ValueError):
            o["value"] = float("nan")
        if not math.isfinite(o["value"]):
            raise BulkError(_i18n.msg("eng.bulkstats.bad_value", "{stat}: the value is not a number", stat=stat))
    units = sheets.live_units(mod)
    out: Dict[str, dict] = {}
    rows: List[dict] = []
    skipped: List[dict] = []
    for t in types:
        if t not in units:
            raise BulkError(_i18n.msg("eng.sheets.native_unit_absent", "Staged unit {unit} is absent from the mod", unit=t))
        fields = sheets.fields_of(units[t])
        cols: Dict[str, object] = {}
        why: Dict[str, str] = {}
        for o in ops:
            col, op, value = o["stat"], o["op"], o["value"]
            reason = _why_not(fields, col, op)
            if reason:
                why[col] = reason
                continue
            before = cols[col] if col in cols else _current(fields, col)
            if col in LISTS:
                after = [v for v in before if v != value] + ([value] if op == "add" else [])
                if op == "add" and value in before:
                    after = before
            elif col in WORDS:
                after = value
            elif before is None:                # charge distance set where there is no line
                after = _new_value(col, 0, op, value)
            else:
                after = _new_value(col, before, op, value)
            cols[col] = after
        for col, reason in why.items():
            skipped.append({"unit": t, "stat": col, "reason": reason})
        for col, after in list(cols.items()):
            was = _current(fields, col)
            if after != was:
                rows.append({"unit": t, "stat": col, "before": was, "after": after})
            else:
                del cols[col]
                skipped.append({"unit": t, "stat": col,
                                "reason": _i18n.msg("eng.bulkstats.no_change", "nothing would change")})
        if cols:
            out[t] = cols
    return out, rows, skipped


def _planned(mod, types, ops):
    fresh = Mod(mod.root)
    d, rows, skipped = draft(fresh, list(types), [dict(o) for o in ops])
    planned = sheet_native.plan_draft(fresh, d, stamp="bulkstats", changes_of=_field_changes)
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
