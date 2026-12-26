"""Phase 130h, part two: a mod's battle model files put into folders.

The user's words (2026-11-29): "unify all textures and mesh based on factions
... as people prefer", then "do faction wise not culture wise", and "i should
also be able to group units together into custom folders or subfolders".

A **group** is a folder under ``data/`` and the model entries going into it,
named directly or through units (a unit brings its soldier, officers and
armour upgrade models). :func:`suggest` makes one group per faction, of the
entries whose units that faction alone owns (rebels aside), in
``unit_models/_Units/<faction>``; the page lets the user rename a group's
folder (any depth, so subfolders too), drop entries, and add groups of their
own.

Each entry's files go as the unit editor's folder move lays them out
(``edit.folder_moves``): meshes in the folder, textures in its ``textures/``.
A file stays where it is, and is listed with the reason, when it is not one of
the mod's own loose files, when an entry outside the groups or one going to
another folder also uses it, when another of the mod's text files names it, or
when a different file already holds its new name. A file whose new name already
holds the same bytes is pointed at that copy and its old one deleted.

Files are renamed in place, not copied (a mod's models are gigabytes and the
drive may be nearly full), and the Log record lists every rename, so Undo
moves each one back; the modeldb and any deleted copy are backed up first.
"""
from __future__ import annotations

import filecmp
import re
import shutil
import time
import unicodedata
from pathlib import Path
from typing import Dict, List

from . import config, edit, modeldb, modeltext
from . import i18n as _i18n
from .logutil import file_op, log

MODELDB_REL = "unit_models/battle_models.modeldb"
ROOT = "unit_models/_Units"
#: owners that are not a faction's own: rebels, and the modeldb's mercenary row
NOT_OWNERS = {"slave", "merc"}


class OrganiseError(Exception):
    """Something the user can fix - shown in the UI, not a traceback."""


def _units_of_entries(mod) -> Dict[str, list]:
    out: Dict[str, list] = {}
    for u in mod.edu.units:
        for n in u.model_names():
            out.setdefault(n.lower(), []).append(u)
    return out


def suggest(mod) -> dict:
    """One group per faction: the entries only its units wear."""
    users = _units_of_entries(mod)
    groups: Dict[str, List[str]] = {}
    shared = 0
    for e in mod.modeldb.entries:
        owners = {f.lower() for u in users.get(e.name.lower(), []) for f in u.ownership} - NOT_OWNERS
        if len(owners) == 1:
            groups.setdefault(owners.pop(), []).append(e.name)
        else:
            shared += 1
    names = getattr(mod, "faction_names", None) or {}
    return {"mod": mod.name, "shared": shared,
            "groups": [{"folder": f"{ROOT}/{_slug(names.get(f, '')) or f}", "faction": f,
                        "name": names.get(f, ""), "entries": sorted(es)}
                       for f, es in sorted(groups.items())]}


def _resolve(mod, groups: List[dict]) -> List[dict]:
    """Each group's folder checked and its entries, units turned into entries."""
    by = mod.modeldb.by_name()
    units = {u.type.lower(): u for u in mod.edu.units}
    out, taken = [], {}
    for g in groups or []:
        folder = edit._rel_under_data(mod, g.get("folder") or "")
        if not folder:
            raise OrganiseError(_i18n.msg("eng.bmdborganise.bad_folder",
                                          "{folder} is not a folder inside the mod's data folder",
                                          folder=g.get("folder") or "-"))
        names = list(g.get("entries") or [])
        for t in g.get("units") or []:
            u = units.get((t or "").lower())
            if u is None:
                raise OrganiseError(_i18n.msg("eng.bmdborganise.no_unit", "{unit} is not a unit of this mod", unit=t))
            names.extend(u.model_names())
        entries = []
        for n in names:
            e = by.get((n or "").lower())
            if e is None or e.name.lower() in taken:
                continue                      # an entry the modeldb lacks, or one an earlier group took
            taken[e.name.lower()] = folder
            entries.append(e)
        out.append({"folder": folder, "entries": entries})
    return out


#: a file name ending a path, the folders before it left off
_FILE_NAME = re.compile(r"[\w\-.]+\.(?:texture|mesh|dds|tga|png)\b", re.I)


def named_files(mod) -> set:
    """Every model or picture file name the mod's text files in ``data/`` say,
    lowercased: read once, so asking about a thousand files costs nothing."""
    out = set()
    for f in Path(mod.data).glob("*.txt"):
        if f.name.lower() == modeltext.TEXT_REL:
            continue                          # the modeldb itself on a text-models mod
        try:
            text = f.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        out.update(m.lower().replace("\\", "/").rsplit("/", 1)[-1] for m in _FILE_NAME.findall(text))
    return out


def is_named(rel: str, named: set) -> bool:
    """Is this file one the text files name? A name with spaces in it is only
    ever found by its last word, so that counts too: when unsure, it is named."""
    n = Path(rel).name.lower()
    return n in named or n.rsplit(" ", 1)[-1] in named


def _slug(name: str) -> str:
    """A faction's own name as a folder: Ñoldor of Eregion -> noldor_of_eregion."""
    plain = unicodedata.normalize("NFKD", name or "").encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "_", plain.lower()).strip("_")


def plan(mod, groups: List[dict]) -> dict:
    """Every file each group moves, and every file left where it is, with why."""
    data = Path(mod.data)
    resolved = _resolve(mod, groups)
    moving = {e.name.lower() for g in resolved for e in g["entries"]}
    want: Dict[str, Dict[str, str]] = {}          # file key -> {new rel: old rel}
    for g in resolved:
        for e in g["entries"]:
            for old, new in edit.folder_moves(e, g["folder"]).items():
                want.setdefault(modeldb.path_key(old), {})[new] = old
    users: Dict[str, set] = {}
    for e in mod.modeldb.entries:
        for p in e.mesh_files() + e.texture_files():
            users.setdefault(modeldb.path_key(p), set()).add(e.name.lower())
    named = named_files(mod)
    moves, same, kept = [], [], []
    seen_new: Dict[str, str] = {}
    for key, targets in sorted(want.items()):
        old = next(iter(targets.values()))
        old = old.replace("\\", "/").lstrip("/")
        old = old[5:] if old.lower().startswith("data/") else old
        why = ""
        if len(targets) > 1:
            why = "folders"
        elif users.get(key, set()) - moving:
            why = "shared"
        elif not (data / old).is_file():
            why = "not_mod"
        elif is_named(old, named):
            why = "named"
        new = next(iter(targets))
        if not why and modeldb.path_key(new) in seen_new and seen_new[modeldb.path_key(new)] != key:
            why = "clash"
        if not why and (data / new).exists():
            if (data / new).is_file() and filecmp.cmp(data / old, data / new, shallow=False):
                same.append({"old": old, "new": new})
                seen_new[modeldb.path_key(new)] = key
                continue
            why = "clash"
        if why:
            kept.append({"rel": old, "why": why,
                         "entries": sorted(users.get(key, set()))[:6]})
            continue
        seen_new[modeldb.path_key(new)] = key
        moves.append({"old": old, "new": new})
        for pbr, pbr_new in zip(modeldb.pbr_beside(old), modeldb.pbr_beside(new)):
            if (data / pbr).is_file() and not (data / pbr_new).exists():
                moves.append({"old": pbr, "new": pbr_new})      # M2EX's PBR files, beside their texture
    return {"mod": mod.name, "moves": moves, "same": same, "kept": kept,
            "groups": [{"folder": g["folder"], "entries": [e.name for e in g["entries"]]} for g in resolved]}


def apply(mod, groups: List[dict]) -> dict:
    """Rename the files, point the modeldb at them, one Log record for Undo."""
    p = plan(mod, groups)
    if not p["moves"] and not p["same"]:
        raise OrganiseError(_i18n.msg("eng.bmdborganise.nothing", "every file is in its folder already, or has to stay where it is"))
    data = Path(mod.data)
    path_map = {m["old"]: m["new"] for m in p["moves"] + p["same"]}
    db = mod.modeldb
    saved = [(e, e.raw) for e in db.entries]
    changed = 0
    try:
        for e in db.entries:
            raw = modeldb.rewrite_entry_paths(e.raw, path_map, pad=e.first_entry_pad)
            if raw != e.raw:
                e.raw = raw
                changed += 1
        text = db.to_text()
    finally:
        for e, raw in saved:
            e.raw = raw

    tid = config.new_transfer_id()
    backup_root = config.backup_root_for(tid)
    manifest: Dict[str, list] = {"backed_up": [], "created": [], "moved": []}

    def backup(rel: str) -> None:
        src = data / rel
        if rel in manifest["backed_up"] or not src.is_file():
            return
        dest = backup_root / "data" / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dest)
        manifest["backed_up"].append(rel)

    emptied = set()
    try:
        db_rel, text, enc = modeltext.redirect(mod, MODELDB_REL, text, modeldb.ENCODING)
        backup(db_rel)
        for m in p["moves"]:
            src, dst = data / m["old"], data / m["new"]
            dst.parent.mkdir(parents=True, exist_ok=True)
            config.replace(src, dst)
            manifest["moved"].append([m["old"], m["new"]])
            file_op("MOVE", src, f"-> {dst}")
            emptied.add(src.parent)
        for m in p["same"]:
            backup(m["old"])
            (data / m["old"]).unlink()
            file_op("DELETE", data / m["old"], f"the same bytes are already at {m['new']}")
            emptied.add((data / m["old"]).parent)
        out = data / db_rel
        tmp = out.with_name(out.name + ".new")
        tmp.write_text(text, encoding=enc)
        config.replace(tmp, out)
        file_op("WRITE", out, f"{changed} entries pointed at their folders")
    except BaseException:
        from . import transfer
        transfer._put_back(data, backup_root, manifest)
        mod.__dict__.pop("modeldb", None)
        raise
    # the folders the files left, once empty (Undo makes them again)
    for d in sorted(emptied, key=lambda q: len(q.parts), reverse=True):
        while d != data and data in d.parents:
            try:
                d.rmdir()
            except OSError:
                break
            d = d.parent
    mod.__dict__.pop("modeldb", None)
    rec = {
        "id": tid, "when": time.strftime("%Y-%m-%d %H:%M:%S"),
        "mode": "bmdb", "action": "organise",
        "source": mod.name, "source_root": str(mod.root),
        "dest": mod.name, "dest_root": str(mod.root),
        "unit_type": "battle_models", "resolved_type": "battle_models",
        "options": {"groups": [{"folder": g["folder"], "entries": g["entries"]} for g in p["groups"]]},
        "applied": True, "undone": False, "note": "",
        "summary": _i18n.msg("eng.bmdborganise.summary",
                             "{moved} files moved into {groups} folders, {same} copies already there taken, {kept} left where they are",
                             moved=len(p["moves"]), groups=len(p["groups"]), same=len(p["same"]), kept=len(p["kept"])),
        "warnings": [], "manifest": manifest, "backup_root": str(backup_root),
    }
    config.append_log(rec)
    log.info("ORGANISE %s: %d moved, %d same, %d kept, id=%s", mod.name, len(p["moves"]), len(p["same"]), len(p["kept"]), tid)
    return dict(rec, moves=p["moves"], same=p["same"], kept=p["kept"])
