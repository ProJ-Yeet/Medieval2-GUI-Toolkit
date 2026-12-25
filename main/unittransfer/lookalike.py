"""Units that look the same, in one mod or across several (134).

Three questions the unit list cannot answer, each about the model a unit is
first seen in (its first armour level's, else its soldier line's):

* **the same model**: units whose first mesh is byte for byte one file, whatever
  the entries and the files are called. A garrison copy, a second faction's
  copy, a unit brought in twice from two mods.
* **the same body, other weapons**: meshes that differ, whose vertices on the
  body sheet are the same and which are painted from a sheet of the same name.
  Weapons and shields are painted from the attachment sheet, so they are what
  is left out.
* **stand-ins**: a soldier line shared by ten units or more, which is all those
  units name, while the mod holds an entry named after the unit. That entry is
  probably what the unit was meant to wear. Said, never written.

Ships, engines and their crews never count: their model is the crew, and the
vessel or the engine is what tells them apart. Nor do units on a beast of the
elephant class, unless the beast is the same too: Divide and Conquer's wolves,
trolls and balrogs all "wear" one elephant crew.

The method is M2EX Total Mod's (``unitlib/index.py`` and ``model_twins.py``, MIT).
Decoding a mesh takes about 30 ms, and a big mod has 800 to look at, so both
fingerprints are kept in the cache by the file's path, size and time.
"""
from __future__ import annotations

import hashlib
import json
import os
from collections import Counter
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple

from . import config, gamepack, mesh
from .logutil import caught

#: units on one soldier model before it counts as a stand-in
STAND_IN = 10
_CACHE = "lookalike.json"


def _apart(u) -> bool:
    """A unit told by its ship or engine, not by its men."""
    return ((u.category or "").lower() in ("ship", "siege", "handler") or "artillery" in (u.class_type or "").lower()
            or bool(u.engine or u.ship))


def first_model(u) -> str:
    return (u.upgrade_models or [u.soldier_model])[0].lower()


def body_print(m: "mesh.MeshFile") -> str:
    """The body's fingerprint: every vertex a triangle uses on the main sheet
    (u in 0..1 as :mod:`mesh` hands it out), place and coordinate, in any order.
    A group of one triangle is equipment emptied out. ``""``: no body."""
    import numpy as np
    uv = np.frombuffer(m.uvs, "<f4").reshape(-1, 2) if len(m.uvs) else np.zeros((0, 2), "<f4")
    pos = np.frombuffer(m.positions, "<f4").reshape(-1, 3)
    used = [np.frombuffer(g.indices, "<u2") for g in m.groups if len(g.indices) > 3]
    if not used or not len(uv):
        return ""
    idx = np.unique(np.concatenate(used))
    idx = idx[idx < min(len(uv), len(pos))]
    idx = idx[np.mod(uv[idx, 0], 2.0) < 1.0]
    if not len(idx):
        return ""
    rows = np.round(np.concatenate([pos[idx], uv[idx]], axis=1).astype("<f4"), 3) + 0.0       # no -0.0
    return hashlib.md5(np.unique(rows, axis=0).tobytes()).hexdigest()


class _Prints:
    """The fingerprints of mesh files, kept between runs."""

    def __init__(self):
        self.path = config.cache_dir() / _CACHE
        try:
            self.held = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            self.held = {}
        self.fresh = False

    def of(self, path: Path, body: bool) -> Tuple[str, str]:
        """``(the file's hash, its body's)``, the second only when asked."""
        st = path.stat()
        key = f"{str(path).lower()}|{st.st_size}|{st.st_mtime_ns}"
        got = self.held.get(key) or {}
        if "file" not in got or (body and "body" not in got):
            raw = path.read_bytes()
            got = dict(got, file=hashlib.md5(raw).hexdigest())
            if body:
                try:
                    got["body"] = body_print(mesh.read_mesh_bytes(raw, str(path)))
                except mesh.MeshError:
                    got["body"] = ""
            self.held[key] = got
            self.fresh = True
        return got["file"], got.get("body", "")

    def save(self) -> None:
        if not self.fresh:
            return
        try:
            tmp = self.path.with_suffix(f".{os.getpid()}.part")
            tmp.write_text(json.dumps(self.held), encoding="utf-8")
            config.replace(tmp, self.path)
        except OSError as exc:
            caught("LOOK   the fingerprints were not kept: %s", exc)


def _sheets(entry) -> set:
    """The names of an entry's main textures, without their folders: a unit
    brought from another mod keeps the names and changes the folder."""
    return {t.texture.replace("\\", "/").rsplit("/", 1)[-1].lower() for t in entry.main_textures if t.texture}


def _twins(rows: List[dict]) -> List[List[dict]]:
    """Rows of one body, split into those that share a sheet, directly or
    through one another."""
    groups: List[Tuple[set, List[dict]]] = []
    for r in rows:
        sheets, mine = set(r["_sheets"]), [r]
        rest = []
        for other, members in groups:
            if other & sheets:
                sheets |= other
                mine = members + mine
            else:
                rest.append((other, members))
        groups = rest + [(sheets, mine)]
    return [members for _s, members in groups]


def look(mods: List, bodies: bool = True, progress: Optional[Callable[[int, str], None]] = None) -> dict:
    """``{"same", "bodies", "standins", "units", "unread"}`` over ``mods``.

    ``same`` and ``bodies`` are lists of groups, each a list of
    ``{mod, unit, name, model}``, the biggest first."""
    say = progress or (lambda pct, label: None)
    prints, rows, unread, standins = _Prints(), [], [], []
    todo = []
    for mod in mods:
        entries = mod.model_view.by_name()
        units = list(mod.edu.units)
        shared = Counter((u.soldier_model or "").lower() for u in units)
        for u in units:
            if _apart(u) or not (u.soldier_model or u.upgrade_models):
                continue
            loc = mod.loc.get(u.dictionary)
            row = {"mod": mod.name, "unit": u.type, "name": (loc.name.strip() if loc and loc.name else "") or u.type,
                   "model": first_model(u)}
            mount = mod.mount_def(u.mount) if u.mount else None
            row["_beast"] = u.mount.lower() if mount and (mount.mount_class or "").lower() == "elephant" else ""
            soldier = (u.soldier_model or "").lower()
            if shared[soldier] >= STAND_IN and {first_model(u), *(m.lower() for m in u.upgrade_models)} == {soldier}:
                own = next((n for n in (u.type.lower(), (u.dictionary or "").lower(), u.type.lower().replace(" ", "_"))
                            if n in entries and n != soldier), "")
                if own:
                    standins.append(dict(row, own=own, shared=shared[soldier]))
            entry = entries.get(row["model"])
            if entry is None or not entry.lods or not entry.lods[0][0]:
                unread.append(row)
                continue
            todo.append((mod, row, entry))
    held: Dict[Tuple[str, str], Tuple[str, str]] = {}
    for i, (mod, row, entry) in enumerate(todo):
        if not i % 20:
            say(5 + 90 * i // max(1, len(todo)), row["model"])
        key = (mod.name, row["model"])
        if key not in held:
            path, _where = gamepack.lookup(entry.lods[0][0], mod)
            try:
                held[key] = prints.of(path, bodies) if path is not None else ("", "")
            except OSError:
                held[key] = ("", "")
        row["_file"], row["_body"] = held[key]
        row["_sheets"] = _sheets(entry)
        (rows if row["_file"] else unread).append(row)
    prints.save()

    def grouped(key: str) -> List[List[dict]]:
        out: Dict[str, List[dict]] = {}
        for r in rows:
            if r[key]:
                out.setdefault(r[key] + "|" + r["_beast"], []).append(r)
        return [g for g in out.values() if len(g) > 1]

    same = grouped("_file")
    twins = [t for g in grouped("_body") for t in _twins(g) if len({r["_file"] for r in t}) > 1]

    def plain(groups):
        return [[{k: v for k, v in r.items() if not k.startswith("_")} for r in g]
                for g in sorted(groups, key=lambda g: (-len(g), g[0]["name"].lower()))]

    return {"mods": [m.name for m in mods], "same": plain(same), "bodies": plain(twins),
            "standins": standins, "units": len(rows), "unread": len(unread)}
