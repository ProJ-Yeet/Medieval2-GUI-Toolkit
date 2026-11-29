"""Phase 130g: a model entry's normal maps made again from its colour sheets.

Every normal sheet an entry's texture lines name (``main`` and ``attach``) is
made from the colour sheet beside it on that line, the first one where
several factions' sheets share one normal, by Armory Studio's height-to-normal
step (``armbake.normal_pixels``: the sheet's lightness as height, blurred,
tilted by ``strength``). Written into the mod's ``data/`` at the path the line
names, as a DXT5 ``.texture`` with mipmaps (or a ``.dds`` where the line names
one), each file it replaces backed up first and one Log record for Undo.

``plan`` writes nothing: the normals, the sheet each comes from, whether the
mod has it now and how many other entries name the same normal.
"""
from __future__ import annotations

import io
import os
import shutil
import time
from pathlib import Path
from typing import Dict, List

import numpy as np

from . import armbake, config, gamepack, modeldb, sprites
from . import i18n as _i18n
from .logutil import file_op, log


class NormalError(Exception):
    """Something the user can fix - shown in the UI, not a traceback."""


def _clean(rel: str) -> str:
    rel = (rel or "").replace("\\", "/").strip().lstrip("/")
    return rel[5:] if rel.lower().startswith("data/") else rel


def _entries(mod, names: List[str]) -> list:
    by = mod.modeldb.by_name()
    out = []
    for n in names or []:
        e = by.get((n or "").lower())
        if e is None:
            raise NormalError(_i18n.msg("eng.normalregen.no_entry", "{name} is not a model entry of this mod", name=n))
        out.append(e)
    if not out:
        raise NormalError(_i18n.msg("eng.normalregen.nothing", "no model entry was named"))
    return out


def plan(mod, names: List[str]) -> dict:
    """The normals the entries name, each with the colour sheet it is made from."""
    entries = _entries(mod, names)
    rows: Dict[str, dict] = {}
    for e in entries:
        for t in list(e.main_textures) + list(e.attach_textures):
            if not t.normal or t.normal == "0" or not t.texture or t.texture == "0":
                continue
            key = modeldb.path_key(t.normal)
            r = rows.get(key)
            if r is None:
                r = rows[key] = {"normal": _clean(t.normal), "texture": _clean(t.texture),
                                 "factions": [], "entries": []}
            if t.faction not in r["factions"]:
                r["factions"].append(t.faction)
            if e.name not in r["entries"]:
                r["entries"].append(e.name)
    picked = {e.name.lower() for e in entries}
    for key, r in rows.items():
        src, where = gamepack.lookup(r["texture"], mod)
        r["readable"] = bool(src and src.is_file())
        r["from"] = where
        r["in_mod"] = (Path(mod.data) / r["normal"]).is_file()
        r["shared_with"] = sorted({o.name for o in mod.modeldb.entries
                                   if o.name.lower() not in picked
                                   and any(modeldb.path_key(t.normal) == key
                                           for t in list(o.main_textures) + list(o.attach_textures))})
    return {"mod": mod.name, "rows": list(rows.values())}


def make(src: Path, setting: dict) -> "Image.Image":
    """The normal map of one colour sheet, as an RGBA image."""
    from PIL import Image
    from . import icons
    data = icons._decode_to_png(Path(src), 0)
    if data is None:
        raise NormalError(_i18n.msg("eng.armory.sheet_unreadable", "{name} will not decode", name=Path(src).name))
    rgba = np.asarray(Image.open(io.BytesIO(data)).convert("RGBA"))
    return Image.fromarray(armbake.normal_pixels(rgba, setting), "RGBA")


def apply(mod, names: List[str], setting: dict = None) -> dict:
    """Write every normal :func:`plan` lists, backed up, as one Log record."""
    setting = dict(armbake.NORMAL_GENERIC, **(setting or {}))
    p = plan(mod, names)
    data = Path(mod.data)
    tid = config.new_transfer_id()
    backup_root = config.backup_root_for(tid)
    manifest: Dict[str, List[str]] = {"backed_up": [], "created": []}
    done, skipped = [], []
    try:
        for r in p["rows"]:
            src, _where = gamepack.lookup(r["texture"], mod)
            if not src or not src.is_file():
                skipped.append(r["normal"])
                continue
            img = make(src, setting)
            rel = r["normal"]
            out = data / rel
            if out.is_file():
                dest = backup_root / "data" / rel
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(out, dest)
                manifest["backed_up"].append(rel)
                file_op("BACKUP", out, f"-> {dest}")
            else:
                manifest["created"].append(rel)
            out.parent.mkdir(parents=True, exist_ok=True)
            raw = armbake.dds_with_mipmaps(img, normal=True)
            tmp = out.with_name(out.name + ".new")
            tmp.write_bytes(raw if out.suffix.lower() == ".dds" else sprites.dds_to_texture(raw))
            os.replace(tmp, out)
            file_op("WRITE", out, "normal map made again")
            done.append(rel)
    except BaseException:
        from . import transfer
        transfer._put_back(data, backup_root, manifest)
        raise
    what = ", ".join(e for e in names[:3]) + ("…" if len(names) > 3 else "")
    rec = {
        "id": tid, "when": time.strftime("%Y-%m-%d %H:%M:%S"),
        "mode": "bmdb", "action": "normals",
        "source": mod.name, "source_root": str(mod.root),
        "dest": mod.name, "dest_root": str(mod.root),
        "unit_type": what, "resolved_type": what,
        "options": {"setting": setting}, "applied": True, "undone": False, "note": "",
        "summary": _i18n.msg("eng.normalregen.summary", "{n} normal maps made again for {what}",
                             n=len(done), what=what),
        "warnings": [], "manifest": manifest, "backup_root": str(backup_root),
    }
    config.append_log(rec)
    log.info("NORMALS %s in %s: %d written, %d skipped, id=%s", what, mod.name, len(done), len(skipped), tid)
    return dict(rec, done=done, skipped=skipped)
