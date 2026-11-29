"""Phase 130h, part one: the modeldb's byte-identical textures made one.

Every texture and normal map the mod's battle models name, of the files in the
mod's own ``data/``, is compared by size and then by SHA-1. Each group of
identical files keeps one copy (the one most texture lines name; of equals the
shortest path, then the first by name), every line naming another copy is
pointed at it, and a copy no line names any more is deleted unless another of
the mod's text files mentions it. Files in the game or its packs are never
touched. Every file changed or deleted is backed up first, as one Log record,
so Undo puts every byte back.

The other half of 130h (one set of textures per culture or faction) waits on
the user's answer to what it keeps when two factions' sheets differ.
"""
from __future__ import annotations

import hashlib
import os
import shutil
import time
from collections import defaultdict
from pathlib import Path
from typing import Dict, List

from . import config, modeldb, modeltext
from . import i18n as _i18n
from .logutil import file_op, log

MODELDB_REL = "unit_models/battle_models.modeldb"
KINDS = ("texture", "normal")


def _clean(rel: str) -> str:
    rel = (rel or "").replace("\\", "/").strip().lstrip("/")
    return rel[5:] if rel.lower().startswith("data/") else rel


def _uses(mod) -> Dict[str, dict]:
    """Every texture or normal path the modeldb names, by path key: its
    spelling, how many lines name it and in which entries."""
    out: Dict[str, dict] = {}
    for e in mod.modeldb.entries:
        for t in list(e.main_textures) + list(e.attach_textures):
            for p in (t.texture, t.normal):
                if not p or p == "0":
                    continue
                k = modeldb.path_key(p)
                u = out.setdefault(k, {"rel": _clean(p), "lines": 0, "entries": set()})
                u["lines"] += 1
                u["entries"].add(e.name)
    return out


def _digest(path: Path) -> str:
    h = hashlib.sha1()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def plan(mod) -> dict:
    """The groups of identical files, each with the copy kept, and the bytes freed."""
    data = Path(mod.data)
    uses = _uses(mod)
    by_size: Dict[int, List[str]] = defaultdict(list)
    for k, u in uses.items():
        f = data / u["rel"]
        if f.is_file():
            u["size"] = f.stat().st_size
            by_size[u["size"]].append(k)
    groups = []
    for size, keys in by_size.items():
        if len(keys) < 2:
            continue
        by_hash: Dict[str, List[str]] = defaultdict(list)
        for k in keys:
            by_hash[_digest(data / uses[k]["rel"])].append(k)
        for digest, same in by_hash.items():
            if len(same) < 2:
                continue
            same.sort(key=lambda k: (-uses[k]["lines"], len(uses[k]["rel"]), uses[k]["rel"].lower()))
            keep, rest = same[0], same[1:]
            groups.append({"keep": uses[keep]["rel"], "size": size,
                           "copies": [{"rel": uses[k]["rel"], "lines": uses[k]["lines"],
                                       "entries": sorted(uses[k]["entries"])} for k in rest]})
    groups.sort(key=lambda g: -g["size"] * len(g["copies"]))
    return {"mod": mod.name, "groups": groups,
            "files": sum(len(g["copies"]) for g in groups),
            "bytes": sum(g["size"] * len(g["copies"]) for g in groups)}


def _mentioned_elsewhere(mod, rels: List[str]) -> set:
    """The paths among ``rels`` that one of the mod's text files in ``data/``
    names: never deleted, since something other than the modeldb reads them."""
    # the bare file name is enough to keep it: a cautious reading
    texts = []
    for f in Path(mod.data).glob("*.txt"):
        try:
            texts.append(f.read_text(encoding="utf-8", errors="replace").lower())
        except OSError:
            continue
    return {r for r in rels if any(Path(r).name.lower() in t for t in texts)}


def apply(mod, delete: bool = True) -> dict:
    """Point every copy's lines at the kept file, and delete the copies left unnamed."""
    p = plan(mod)
    if not p["groups"]:
        raise ValueError(_i18n.msg("eng.bmdbdedupe.nothing", "the modeldb names no two identical texture files"))
    moved = {modeldb.path_key(c["rel"]): g["keep"] for g in p["groups"] for c in g["copies"]}
    data = Path(mod.data)
    db = mod.modeldb
    saved = [(e, e.raw) for e in db.entries]
    changed = 0
    try:
        for e in db.entries:
            idx = {}
            for sl in modeldb.path_slots_raw(e.raw, pad=e.first_entry_pad):
                if sl["kind"] in KINDS and modeldb.path_key(sl["value"]) in moved:
                    # the kept file in the line's own spelling of data/
                    keep = moved[modeldb.path_key(sl["value"])]
                    idx[sl["i"]] = ("data/" + keep) if sl["value"].replace("\\", "/").lower().startswith("data/") else keep
            if idx:
                e.raw = modeldb.rewrite_paths_indexed(e.raw, idx, pad=e.first_entry_pad)
                changed += len(idx)
        text = db.to_text()
    finally:
        for e, raw in saved:
            e.raw = raw

    tid = config.new_transfer_id()
    backup_root = config.backup_root_for(tid)
    manifest: Dict[str, List[str]] = {"backed_up": [], "created": []}

    def backup(rel: str) -> None:
        src = data / rel
        if rel in manifest["backed_up"] or not src.is_file():
            return
        dest = backup_root / "data" / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dest)
        manifest["backed_up"].append(rel)
        file_op("BACKUP", src, f"-> {dest}")

    deleted, kept_named = [], []
    try:
        db_rel, text, enc = modeltext.redirect(mod, MODELDB_REL, text, modeldb.ENCODING)
        backup(db_rel)
        out = data / db_rel
        tmp = out.with_name(out.name + ".new")
        tmp.write_text(text, encoding=enc)
        os.replace(tmp, out)
        file_op("WRITE", out, f"{changed} texture lines pointed at one copy")
        if delete:
            copies = [c["rel"] for g in p["groups"] for c in g["copies"]]
            named = _mentioned_elsewhere(mod, copies)
            for rel in copies:
                if rel in named:
                    kept_named.append(rel)
                    continue
                backup(rel)
                (data / rel).unlink()
                file_op("DELETE", data / rel, "an identical copy, its lines pointed at the kept one")
                deleted.append(rel)
    except BaseException:
        from . import transfer
        transfer._put_back(data, backup_root, manifest)
        mod.__dict__.pop("modeldb", None)
        raise
    mod.__dict__.pop("modeldb", None)
    freed = sum(g["size"] for g in p["groups"] for c in g["copies"] if c["rel"] in deleted)
    rec = {
        "id": tid, "when": time.strftime("%Y-%m-%d %H:%M:%S"),
        "mode": "bmdb", "action": "texture_dedupe",
        "source": mod.name, "source_root": str(mod.root),
        "dest": mod.name, "dest_root": str(mod.root),
        "unit_type": "battle_models", "resolved_type": "battle_models",
        "options": {"delete": delete}, "applied": True, "undone": False, "note": "",
        "summary": _i18n.msg("eng.bmdbdedupe.summary",
                             "{lines} texture lines pointed at one copy each; {n} identical files deleted, {mb} MB freed",
                             lines=changed, n=len(deleted), mb="%.1f" % (freed / 1e6)),
        "warnings": [_i18n.msg("eng.bmdbdedupe.kept_named", "{rel} kept: another of the mod's files names it", rel=r)
                     for r in kept_named],
        "manifest": manifest, "backup_root": str(backup_root),
    }
    config.append_log(rec)
    log.info("TEXTURE DEDUPE %s: %d lines, %d deleted, %d kept as named, id=%s",
             mod.name, changed, len(deleted), len(kept_named), tid)
    return dict(rec, lines=changed, deleted=deleted, kept_named=kept_named, freed=freed)
