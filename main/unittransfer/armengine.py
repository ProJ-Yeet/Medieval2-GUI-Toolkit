"""Armory siege engines: list them, and install a model as one.

A siege engine is not a modeldb entry. ``descr_engines.txt`` names a ``.mesh``
for each of its model groups (normal, dying, dead), and the mesh carries its
own textures: the LOD record after the bone table holds seventeen texture
slots, the first the colour sheet and the second the normal map, filled on an
engine where a unit leaves them empty (meshwrite.CHARACTER_LOD_BODY).

Installing writes the Armory's bake as the engine's normal model: the mesh
under ``siege_engines/`` with the target engine's own LOD record, its first
two slots pointed at the bake's sheets copied to ``siege_engines/textures/``;
then ``descr_engines.txt`` either repoints that engine's normal meshes
(``action`` repoint) or gets a copy of its block as a new engine type
(``new``). The dying and dead models stay the engine's. Undo takes it all back.
"""
from __future__ import annotations

import re
import shutil
import struct
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from . import config, engines, gamepack, mesh, meshwrite
from . import i18n as _i18n
from . import keyblock as kb
from .logutil import file_op, log

REL = "descr_engines.txt"
FOLDER = "siege_engines"
NAME_RE = re.compile(r"[A-Za-z0-9_\-]+")


class EngineError(ValueError):
    pass


def rows(mod) -> List[dict]:
    """Every engine's normal model, for the Armory's import list: where its
    mesh is (the mod, the game or its packs) as a path the Armory can open."""
    out = []
    for e in mod.engine_file.engines:
        g = next((g for g in e.groups if g.name.lower() == "normal" and g.meshes), None)
        if g is None:
            continue
        path, _where = gamepack.lookup(g.meshes[0], mod)
        out.append({"engine": e.type, "culture": e.culture, "class": e.engine_class,
                    "mesh": g.meshes[0], "skeleton": g.skeleton,
                    "path": str(path) if path is not None and path.is_file() else ""})
    return out


def lod_textures(body: bytes) -> Tuple[List[str], int]:
    """The texture slots of an LOD record and where the slots end."""
    n = struct.unpack_from("<I", body, 0)[0]
    p, out = 4, []
    for _ in range(n):
        ln = struct.unpack_from("<I", body, p)[0]
        out.append(body[p + 4:p + 4 + ln].decode("latin-1"))
        p += 4 + ln
    return out, p


def retexture(body: bytes, slots: Dict[int, str]) -> bytes:
    """``body`` with texture slot ``i`` set to ``slots[i]``, the rest as it was."""
    names, end = lod_textures(body)
    for i, v in slots.items():
        if i < len(names):
            names[i] = v
    out = struct.pack("<I", len(names))
    for s in names:
        raw = s.encode("latin-1")
        out += struct.pack("<I", len(raw)) + raw
    return out + body[end:]


@dataclass
class EnginePlan:
    mod: object = None
    name: str = ""
    text: str = ""                                          # descr_engines.txt
    files: Dict[str, bytes] = field(default_factory=dict)   # data-relative -> bytes
    changes: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    errors: List[str] = field(default_factory=list)

    def summary(self) -> str:
        return "\n".join([REL] + ["  " + c for c in self.changes])

    def payload(self) -> dict:
        return {"files": sorted(self.files) + ([REL] if self.text else []), "changes": list(self.changes),
                "warnings": list(self.warnings), "errors": list(self.errors), "ok": not self.errors}


def plan(mod, req: dict) -> EnginePlan:
    """``req``: ``engine`` (the one it replaces or copies), ``action`` (repoint
    or new), ``new_name`` (new), ``name`` (the files' name), ``bake_folder``
    and ``stem`` (the Armory bake)."""
    name = str(req.get("name") or "").strip()
    p = EnginePlan(mod=mod, name=name)
    ef = mod.engine_file
    src = next((e for e in ef.engines if e.type.lower() == str(req.get("engine") or "").lower()), None)
    action = req.get("action") or "repoint"
    if src is None:
        p.errors.append(_i18n.msg("eng.armengine.no_engine", "{mod} has no siege engine {engine}",
                                  mod=mod.name, engine=req.get("engine") or ""))
        return p
    group = next((g for g in src.groups if g.name.lower() == "normal" and g.meshes), None)
    if group is None:
        p.errors.append(_i18n.msg("eng.armengine.no_normal", "{engine} has no normal model to replace", engine=src.type))
        return p
    if not NAME_RE.fullmatch(name):
        p.errors.append(_i18n.msg("eng.armengine.bad_name", "give the model a file name of letters, digits, _ and -"))
    new_type = " ".join(str(req.get("new_name") or "").split())
    if action == "new":
        if not new_type:
            p.errors.append(_i18n.msg("eng.armengine.new_name", "give the new siege engine a name"))
        elif any(e.type.lower() == new_type.lower() for e in ef.engines):
            p.errors.append(_i18n.msg("eng.armengine.taken", "{mod} already has a siege engine {engine}",
                                      mod=mod.name, engine=new_type))
    bake = Path(str(req.get("bake_folder") or "")) / f"{req.get('stem') or ''}.mesh"
    if not bake.is_file():
        p.errors.append(_i18n.msg("eng.armengine.no_bake", "export the model first: {path} is not there", path=str(bake)))
    data = Path(mod.data)
    mesh_rel = f"{FOLDER}/{name}.mesh"
    tex_rel, nrm_rel = f"{FOLDER}/textures/{name}.texture", f"{FOLDER}/textures/{name}_normal.texture"
    for rel in (mesh_rel, tex_rel, nrm_rel):
        if (data / rel).exists():
            p.errors.append(_i18n.msg("eng.armengine.file_taken", "{rel} is already in the mod", rel=rel))
    if p.errors:
        return p
    template, _where = gamepack.lookup(group.meshes[0], mod)
    if template is None or not template.is_file():
        p.errors.append(_i18n.msg("eng.armengine.no_template", "{rel} is in neither the mod, the game nor its packs",
                                  rel=group.meshes[0]))
        return p
    lay, parts = meshwrite.read_layout(template.read_bytes(), str(template))
    m = mesh.read_mesh(bake)
    lay = meshwrite.MeshLayout(lod_class=lay.lod_class, lod_name=lay.lod_name,
                               lod_body=retexture(lay.lod_body, {0: tex_rel, 1: nrm_rel}))
    m.layout = lay
    theirs = [b.lower() for b in parts["bones"]]
    ours = [(b or "").lower() for b in m.bones]
    if theirs and ours[:len(theirs)] != theirs:
        p.warnings.append(_i18n.msg("eng.armengine.bones", "the model's bones are not {engine}'s ({bones}): it moves with that engine's skeleton only where they agree",
                                    engine=src.type, bones=", ".join(parts["bones"][:6])))
    p.files[mesh_rel] = meshwrite.write_mesh(m)
    folder = bake.parent
    stem = str(req.get("stem") or "")
    for rel, file in ((tex_rel, folder / f"{stem}.texture"), (nrm_rel, folder / f"{stem}_normal.texture")):
        if file.is_file():
            p.files[rel] = file.read_bytes()
        else:
            p.warnings.append(_i18n.msg("eng.armengine.no_sheet", "{name} is not beside the bake; the engine names it all the same",
                                        name=file.name))
    path_map = {g.lower(): mesh_rel for g in group.meshes}
    if action == "new":
        raw = engines.rewrite_engine_raw(src.raw, type_new=new_type, path_map=path_map)
        body = ef.to_text() if hasattr(ef, "to_text") else ef.preamble + "".join(e.raw for e in ef.engines)
        eol = "\r\n" if "\r\n" in body else "\n"
        if body and not body.endswith(("\n", "\r")):
            body += eol
        p.text = body + raw
        p.changes.append(_i18n.msg("eng.armengine.change_new", "new siege engine {new}, a copy of {engine}, its normal model {mesh}",
                                   new=new_type, engine=src.type, mesh=mesh_rel))
    else:
        p.text = ef.preamble + "".join(
            engines.rewrite_engine_raw(e.raw, path_map=path_map) if e is src else e.raw for e in ef.engines)
        units = [u.type for u in mod.edu.units if (getattr(u, "engine", "") or "").lower() == src.type.lower()]
        p.changes.append(_i18n.msg("eng.armengine.change_repoint", "{engine}: normal model {old} -> {mesh}",
                                   engine=src.type, old=group.meshes[0], mesh=mesh_rel))
        if units:
            p.warnings.append(_i18n.msg("eng.armengine.users", "{n} unit(s) use it: {units}",
                                        n=len(units), units=", ".join(units[:8])))
    return p


def apply(p: EnginePlan) -> dict:
    """Write the engine's files and descr_engines.txt; Undo takes them back."""
    if p.errors or not p.text:
        raise EngineError("; ".join(p.errors) or "nothing to write")
    mod = p.mod
    tid = config.new_transfer_id()
    backup_root = config.backup_root_for(tid)
    data = Path(mod.data)
    manifest = {"backed_up": [], "created": []}
    target = data / REL
    if target.is_file():
        bpath = backup_root / "data" / REL
        bpath.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(target, bpath)
        file_op("BACKUP", target, f"-> {bpath}")
        manifest["backed_up"].append(REL)
    else:
        manifest["created"].append(REL)
    for rel, raw in p.files.items():
        t = data / rel
        t.parent.mkdir(parents=True, exist_ok=True)
        t.write_bytes(raw)
        manifest["created"].append(rel)
        file_op("WRITE", t, f"{len(raw)} bytes")
    kb.write_text(target, p.text, engines.ENCODING)
    file_op("WRITE", target, f"{len(p.text)} chars")
    rec = {
        "id": tid, "when": time.strftime("%Y-%m-%d %H:%M:%S"),
        "mode": "engines", "action": "edit",
        "source": mod.name, "source_root": str(mod.root),
        "dest": mod.name, "dest_root": str(mod.root),
        "unit_type": REL, "resolved_type": p.name,
        "options": {}, "applied": True, "undone": False, "note": "",
        "summary": p.summary(), "warnings": list(p.warnings),
        "manifest": manifest, "backup_root": str(backup_root),
    }
    config.append_log(rec)
    log.info("ENGINE %s in %s, id=%s", "; ".join(p.changes), mod.name, tid)
    return {"id": tid, "record": rec}
