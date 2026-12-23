"""Which units the weapon sounds name: ``unit`` lines of ``descr_sounds_weapons.txt`` (132d).

A gun, a siege engine or a beast that fights sounds like itself only through a
``unit`` line in that file::

    unit NE Ballista, EE Ballista, Elephants Mercs:pri

A unit on none of them plays the file's default, which is a bow or nothing. A
new unit is easily left off, since nothing in the unit file says the line
exists. ``:pri`` and ``:sec`` hold a name to one of the unit's two weapons.

**Told by the company it keeps, not by its kind** (measured 2026-12-23). "Every
elephant" would name 22 units of Divide and Conquer, most of them wolves,
wagons and chariots that ride an elephant-class mount. A unit is missing when
one ON a line works the same engine, fires the same gunpowder shot, or, for a
``:sec`` name, rides the same mount: 22 on Divide and Conquer, all ballistas,
catapults and trebuchets beside listed ones, and 2 on SSHIM, both gunners.
"""
from __future__ import annotations

import os
import shutil
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional

from . import config, keyblock as kb
from . import soundscripts as ss
from .logutil import file_op

REL = "descr_sounds_weapons.txt"
GUNS = ("missile_gunpowder",)


@dataclass
class Place:
    """Where a unit belongs: the line, a unit already on it and why it matches."""
    line: int                  # 0-based
    like: str                  # the unit on that line it is like
    qualifier: str             # "" | ":pri" | ":sec"
    why: str                   # engine | shot | mount | engine_class | gun
    value: str = ""


def _low(v) -> str:
    return (v or "").strip().lower()


def read(mod) -> str:
    p = Path(mod.data) / REL
    return kb.read_text(p, ss.ENCODING) if p.is_file() else ""


def lists(text: str) -> Dict[int, List[str]]:
    """``{line: [names as written]}`` for every ``unit`` line."""
    return {n.head: [x.strip() for x in n.value.split(",") if x.strip()]
            for n in ss.parse_text(REL, text).nodes if n.kw == "unit"}


def _split(name: str):
    base, colon, q = name.partition(":")
    return base.strip(), (colon + q.strip().lower() if colon else "")


def _engine(u) -> str:
    return _low(u.engine) or _low(u.mounted_engine)


def _gun(u) -> bool:
    return len(u.stat_pri) > 6 and _low(u.stat_pri[6]) in GUNS


def _engine_class(mod, u) -> str:
    for name, defs in ((u.engine, mod.engine_defs), (u.mounted_engine, mod.mounted_engine_defs)):
        for b in (defs(name) if name else ()):
            if b.engine_class:
                return _low(b.engine_class)
    return ""


def _keys(mod, u, wide: bool) -> List[tuple]:
    """What makes ``u`` sound like another unit, closest first."""
    out = []
    if _engine(u):
        out.append(("engine", _engine(u)))
    if _gun(u) and _low(u.projectile):
        out.append(("shot", _low(u.projectile)))
    if _low(u.mount):
        out.append(("mount", _low(u.mount)))
    if wide and _engine(u):
        out.append(("engine_class", _engine_class(mod, u)))
    if wide and _gun(u):
        out.append(("gun", "yes"))
    return [k for k in out if k[1]]


def _index(mod, lines: Dict[int, List[str]], wide: bool) -> Dict[tuple, Place]:
    """``{key: Place}`` off the units the lines name, the first to have it."""
    by = {_low(u.type): u for u in mod.edu.units}
    out: Dict[tuple, Place] = {}
    for at, names in lines.items():
        for name in names:
            base, q = _split(name)
            u = by.get(base.lower())
            for key in (_keys(mod, u, wide) if u is not None else ()):
                # the mount answers for the beast's own blows, nothing else does
                if (key[0] == "mount") == (q == ":sec"):
                    out.setdefault(key, Place(at, u.type, q, key[0], key[1]))
    return out


def named(lines: Dict[int, List[str]]) -> set:
    return {_split(n)[0].lower() for names in lines.values() for n in names}


def places(mod, unit, lines: Dict[int, List[str]], home=None,
           index: Optional[Dict[tuple, Place]] = None) -> List[Place]:
    """The lines ``unit`` belongs on by the units already there: one for its
    weapon and one for its mount's.

    ``home`` is the mod a transferred unit comes from. It can bring an engine or
    a shot nothing else in ``mod`` uses, so an engine of the same class, and any
    gun for a gun, count as well."""
    wide = home is not None
    index = _index(mod, lines, wide) if index is None else index
    out: List[Place] = []
    for key in _keys(home if wide else mod, unit, wide):
        hit = index.get(key)
        if hit and not any((p.why == "mount") == (hit.why == "mount") for p in out):
            out.append(hit)
    return out


def missing(mod) -> List[tuple]:
    """``(unit, Place)`` for every unit left off a line its like is on."""
    lines = lists(read(mod))
    if not lines:
        return []
    have, index = named(lines), _index(mod, lines, False)
    return [(u, p) for u in mod.edu.units if _low(u.type) not in have
            for p in places(mod, u, lines, index=index)[:1]]


def add(text: str, name: str, like: str, qualifier: str = "") -> str:
    """``name`` put at the end of the line ``like`` is on, with its qualifier.
    The line's own spacing, comment and ending stay."""
    rows = text.splitlines(keepends=True)
    for at, names in lists(text).items():
        split = [_split(n) for n in names]
        if (like.lower(), qualifier) not in [(b.lower(), q) for b, q in split]:
            continue
        if (name.lower(), qualifier) in [(b.lower(), q) for b, q in split]:
            return text
        body = rows[at].rstrip("\r\n")
        end = rows[at][len(body):]
        code, semi, comment = body.partition(";")
        kept = code.rstrip().rstrip(",")
        rows[at] = f"{kept}, {name}{qualifier}{code[len(code.rstrip()):]}{semi}{comment}{end}"
        return "".join(rows)
    return text


def compiled(mod) -> List[str]:
    """The compiled event files, which the game reads before the scripts."""
    folder = Path(mod.data) / "sounds"
    return [f"sounds/{n}" for n in (os.listdir(folder) if folder.is_dir() else ()) if n.lower() in ("events.dat", "events.idx")]


def apply(mod, unit) -> Optional[dict]:
    """``unit`` put on the lines its like is on, as a job of its own with Undo;
    None when it is on one or nothing is like it."""
    text = read(mod)
    lines = lists(text)
    if not lines or _low(unit.type) in named(lines):
        return None
    found = places(mod, unit, lines)
    new = text
    for p in found:
        new = add(new, unit.type, p.like, p.qualifier)
    if new == text:
        return None
    tid = config.new_transfer_id()
    root, data, gone = config.backup_root_for(tid), Path(mod.data), compiled(mod)
    for rel in (REL, *gone):
        dst = root / "data" / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(data / rel, dst)
    kb.write_text(data / REL, new, ss.ENCODING)
    file_op("WRITE", data / REL, unit.type)
    for rel in gone:
        (data / rel).unlink()
        file_op("DELETE", data / rel, "compiled sound events")
    rec = {"id": tid, "when": time.strftime("%Y-%m-%d %H:%M:%S"), "mode": "sounds", "action": "edit",
           "source": mod.name, "source_root": str(mod.root), "dest": mod.name, "dest_root": str(mod.root),
           "unit_type": unit.type, "resolved_type": unit.type, "options": {}, "applied": True, "undone": False,
           "note": "", "summary": "\n".join(f"{REL}: {unit.type} beside {p.like}" for p in found), "warnings": [],
           "manifest": {"backed_up": [REL, *gone], "created": [], "deleted": gone}, "backup_root": str(root)}
    config.append_log(rec)
    return rec
