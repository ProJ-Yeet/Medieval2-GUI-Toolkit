"""Marks on units: decided while looking, applied together later (135).

Going through a mod's units one by one, most decisions are small and come faster
than the writes would: this one goes, that armour level looks like the last,
ask about this one. A mark is such a decision, kept outside the mod
(``config/unit_marks.json``, by mod folder) and changing nothing in it:

* ``delete``: the unit is to go;
* ``levels``: ``{index: {"model", "other"}}``, an armour level that is to wear
  the look beside it instead of its own: the level before it, or for the first
  one the level after. The level itself stays, since ``armour_ug_levels`` is how
  far an armourer can take the unit;
* ``note``: a comment, which nothing applies and which stays until it is emptied.

:func:`apply` then does all of it as one job: the levels in one edit, each
deletion through the Unit Editor's own planner, and the records of those folded
into one Log entry with one Undo. The idea, and how a run of marks resolves, are
M2EX Total Mod's (``unitlib/marks.py`` and ``samefix.py``, MIT).
"""
from __future__ import annotations

import hashlib
import json
import os
import threading
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from . import cleaner, config, edit, edu as edu_mod, eop, transfer
from . import i18n as _i18n
from .modflags import _key, _root_of

_LOCK = threading.Lock()


class MarkError(ValueError):
    """A mark or a job refused, in words for the person."""


def _path() -> Path:
    return Path(config.CONFIG_DIR) / "unit_marks.json"


def _all() -> Dict[str, dict]:
    try:
        got = json.loads(_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return got if isinstance(got, dict) else {}


def _save(everything: Dict[str, dict]) -> None:
    p = _path()
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(everything, indent=1, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, p)


def load(mod) -> Dict[str, dict]:
    """``{unit type: mark}`` of one mod."""
    return _all().get(_key(_root_of(mod)), {})


def levels_of(unit) -> List[dict]:
    """A unit's armour levels as a mark sees them, one per look: neighbours in
    the same model are one. ``other`` is the look that would take it over."""
    models = [m.lower() for m in unit.armour_ug_models]
    starts = [i for i, m in enumerate(models) if not i or m != models[i - 1]]
    if len(starts) < 2:
        return []
    return [{"index": i, "model": models[i], "other": models[i - 1] if i else models[starts[1]]} for i in starts]


def put(mod, unit_type: str, *, delete: Optional[bool] = None, note: Optional[str] = None,
        level: Optional[int] = None, on: bool = True, clear: bool = False) -> dict:
    """Change one unit's mark, or ``clear`` it; an empty one is forgotten. The
    mark as it is now. A unit no longer in the mod can only be cleared."""
    unit = mod.edu.by_type().get(unit_type)
    if unit is None and not clear:
        raise MarkError(_i18n.msg("eng.marks.no_unit", "{unit} is not a unit of {mod}", unit=unit_type, mod=mod.name))
    with _LOCK:
        everything = _all()
        mine = everything.setdefault(_key(_root_of(mod)), {})
        mark = {} if clear else dict(mine.get(unit_type) or {})
        if delete is not None:
            mark["delete"] = bool(delete)
        if note is not None:
            mark["note"] = " ".join(note.split())[:500]
        if level is not None:
            levels = dict(mark.get("levels") or {})
            levels.pop(str(level), None)
            if on:
                row = next((r for r in levels_of(unit) if r["index"] == level), None)
                if row is None:
                    raise MarkError(_i18n.msg("eng.marks.no_level", "{unit} has no armour level of its own there", unit=unit_type))
                levels[str(level)] = {"model": row["model"], "other": row["other"]}
            mark["levels"] = levels
        mark = {k: v for k, v in mark.items() if v}
        if mark:
            mine[unit_type] = mark
        else:
            mine.pop(unit_type, None)
        if not mine:
            everything.pop(_key(_root_of(mod)), None)
        _save(everything)
        return mark


def _forget(mod, done: Dict[str, dict]) -> None:
    """The applied half of each mark gone, the comments of living units kept."""
    with _LOCK:
        everything = _all()
        mine = everything.get(_key(_root_of(mod)), {})
        for unit_type, mark in done.items():
            now = dict(mine.get(unit_type) or {})
            if mark.get("delete"):
                now = {}
            else:
                left = {i: r for i, r in (now.get("levels") or {}).items() if r != mark["levels"].get(i)}
                now = {k: v for k, v in dict(now, levels=left).items() if v}
            if now:
                mine[unit_type] = now
            else:
                mine.pop(unit_type, None)
        if not mine:
            everything.pop(_key(_root_of(mod)), None)
        _save(everything)


def level_block(mod, unit, levels: Dict[str, dict]) -> Tuple[str, List[str], List[str]]:
    """``(the unit's block with its marked levels resolved, what changed, what
    could not)``. Marks are read against the unit as it is, so level 2 as level 1
    and level 1 as level 0 end on level 0's model both."""
    rows = {r["index"]: r for r in levels_of(unit)}
    lines: List[str] = []
    stale: List[str] = []
    marked = set()
    for key, was in sorted(levels.items(), key=lambda kv: int(kv[0])):
        i = int(key)
        now = rows.get(i)
        if now is None or (now["model"], now["other"]) != (was["model"], was["other"]):
            stale.append(_i18n.msg("eng.marks.stale", "the mark on {model} no longer fits: the unit's armour models have changed since", model=was["model"]))
            continue
        marked.add(i)
    if not marked:
        return unit.raw, lines, stale
    names = list(unit.armour_ug_models)
    old = [n.lower() for n in names]
    starts = sorted(rows)
    ends = dict(zip(starts, starts[1:] + [len(names)]))
    keep = next((s for s in starts if s not in marked), None)
    if keep is None:
        stale.append(_i18n.msg("eng.marks.none_left", "every level is marked, which would leave the unit no model of its own"))
        return unit.raw, lines, stale
    for s in starts:
        if s in marked:
            take = names[keep] if s < keep else names[s - 1]
            names[s:ends[s]] = [take] * (ends[s] - s)
    block = edu_mod.set_field_indexed(unit.raw, "armour_ug_models", 1, ", ".join(names))
    lines.append(f"armour_ug_models = {', '.join(names)}")
    # the first level is what the soldier line shows, and that line is also where
    # every man's animations come from
    if names[0].lower() != old[0] and unit.soldier_model.lower() == old[0]:
        why = edit.skeleton_misfit(mod, unit, names[0])
        if why:
            lines.append(_i18n.msg("eng.marks.soldier_kept", "the soldier line stays on {model}: {why}", model=unit.soldier_model, why=why))
        else:
            block = edu_mod.set_model_slot(block, "soldier", names[0])
            lines.append(f"soldier -> {names[0]}")
    return block, lines, stale


def _levels_plan(mod, marks: Dict[str, dict], opts: "edit.DeleteOptions") -> "edit.EditPlan":
    """Every marked level of every unit that stays, as one edit."""
    from . import bmdb
    by = mod.edu.by_type()
    plan = edit.EditPlan(mod=mod, unit_type="", request=edit.EditRequest(unit=""))
    blocks: Dict[str, str] = {}
    freed: set = set()
    for unit_type, mark in marks.items():
        unit = by.get(unit_type)
        if unit is None or mark.get("delete") or not mark.get("levels"):
            continue
        block, notes, _stale = level_block(mod, unit, mark["levels"])
        if block == unit.raw:
            continue
        blocks[unit_type] = block
        freed |= set(unit.model_names()) - set(edu_mod.parse_text(block).units[0].model_names())
        plan.changes += [f"{unit_type}: {n}" for n in notes]
    if not blocks:
        return plan
    edit._take_split(plan, eop.compose(mod, eop.edited(mod.edu.units, blocks)))
    if opts.remove_models and freed:
        used = {m for u in mod.edu.units for m in
                (edu_mod.parse_text(blocks[u.type]).units[0] if u.type in blocks else u).model_names()}
        used |= {m for _mount, m in mod.mount_uses}
        used |= {n.lower() for n in bmdb._character_models(mod)}
        used |= {n.lower() for n, _where in bmdb._campaign_models(mod)}
        used |= {n.lower() for n in bmdb.name_mentions(mod)}
        entries = mod.modeldb.by_name()
        gone = [n for n in sorted(freed - used) if n in entries and not entries[n].first_entry_pad]
        for name in gone:
            plan.entry_deletes.append(name)
            plan.changes.append(f"model entry '{name}' removed (nothing else uses it)")
        if opts.remove_assets:
            for name in gone:
                for rel in entries[name].mesh_files() + entries[name].texture_files():
                    if rel not in plan.deletes and (mod.data / rel).exists() and not edit._asset_shared(mod, rel, gone):
                        plan.deletes.append(rel)
                        plan.changes.append(f"deleted data/{rel}")
    return plan


def _token(mod, marks: Dict[str, dict]) -> str:
    stamp = [json.dumps(marks, sort_keys=True)]
    for p in (mod.edu_path, mod.modeldb_path):
        st = Path(p).stat() if Path(p).exists() else None
        stamp.append(f"{st.st_size}|{st.st_mtime_ns}" if st else "")
    return hashlib.sha1("\n".join(stamp).encode("utf-8")).hexdigest()


def options(raw: Optional[dict]) -> "edit.DeleteOptions":
    raw = raw or {}
    return edit.DeleteOptions(remove_loc=True, remove_models=raw.get("remove_models", True) is not False,
                              remove_assets=bool(raw.get("remove_assets")), remove_icons=bool(raw.get("remove_icons")))


def _delete_plan(mod, unit_type: str, opts) -> "edit.EditPlan":
    return edit.plan_edit(mod, edit.EditRequest(unit=unit_type, delete=True, delete_options=opts))


def plan(mod, opts: "edit.DeleteOptions") -> dict:
    """What :func:`apply` would do, unit by unit, and what stands in the way."""
    marks, by, rows = load(mod), mod.edu.by_type(), []
    for unit_type, mark in sorted(marks.items(), key=lambda kv: kv[0].lower()):
        unit = by.get(unit_type)
        loc = mod.loc.get(unit.dictionary) if unit is not None else None
        row = {"unit": unit_type, "name": (loc.name.strip() if loc and loc.name else "") or unit_type,
               "note": mark.get("note", ""), "delete": bool(mark.get("delete")), "gone": unit is None,
               "levels": len(mark.get("levels") or {}), "changes": [], "warnings": []}
        if unit is None:
            row["warnings"] = [_i18n.msg("eng.marks.no_unit", "{unit} is not a unit of {mod}", unit=unit_type, mod=mod.name)]
        elif mark.get("delete"):
            p = _delete_plan(mod, unit_type, opts)
            row["changes"], row["warnings"] = list(p.changes), list(p.errors) + list(p.warnings)
        elif mark.get("levels"):
            _block, row["changes"], row["warnings"] = level_block(mod, unit, mark["levels"])
        rows.append(row)
    whole = _levels_plan(mod, marks, opts)
    return {"rows": rows, "token": _token(mod, marks),
            "entries": list(whole.entry_deletes), "files": len(whole.deletes),
            "jobs": sum(1 for r in rows if r["changes"])}


def apply(mod, opts: "edit.DeleteOptions", token: str) -> dict:
    """Every mark that can be, as one Log record. All of it or none of it."""
    from . import luaapi
    marks = load(mod)
    if token != _token(mod, marks):
        raise MarkError(_i18n.msg("eng.marks.changed", "the marks or the mod's files changed since this was checked; check again"))
    by = mod.edu.by_type()
    records, warnings = [], []
    done = {t: m for t, m in marks.items() if t in by and not m.get("delete") and m.get("levels")
            and level_block(mod, by[t], m["levels"])[0] != by[t].raw}
    lines: List[str] = []
    try:
        whole = _levels_plan(mod, marks, opts)
        if whole.edu_text or whole.eop_texts:
            records.append(edit.apply_edit(whole))
            lines += whole.changes
        for unit_type, mark in marks.items():
            if not mark.get("delete") or unit_type not in by:
                continue
            p = _delete_plan(mod, unit_type, opts)
            records.append(edit.apply_edit(p))
            lines += [f"{unit_type}: {c}" for c in p.changes]
            warnings += p.warnings
            done[unit_type] = mark
    except Exception:
        for rec in reversed(records):
            transfer.undo(rec["id"], text=False)
        mod.drop_caches()
        raise
    if not records:
        raise MarkError(_i18n.msg("eng.marks.nothing", "no mark here changes anything"))
    said = [f"{len(done)} marked unit(s) in {mod.name}", *(f"  {x}" for x in lines), *(f"  ! {w}" for w in warnings)]
    rec = luaapi._fold(mod, records, "", [], warnings, head={
        "mode": "edit", "action": "marks", "options": {}, "summary": "\n".join(said)})
    cleaner.refresh_for(mod.root, rec)
    _forget(mod, done)
    mod.drop_caches()
    return {"id": rec["id"], "units": sorted(done), "summary": rec["summary"], "warnings": warnings}
