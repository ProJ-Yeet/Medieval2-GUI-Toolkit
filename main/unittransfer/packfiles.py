"""Unpack files out of the game's ``.pack`` archives.

The packs a mod reads are its own (a Kingdoms campaign keeps every file there)
and then the base game's, and :mod:`unittransfer.gamepack` reads both. This
module lists what is in them and copies files out, two ways:

* into the mod's ``data/``, one Log entry with Undo, and a loose file that is
  already there is left alone unless the person says to replace it;
* into a folder the person chose, as ``<folder>/data/...``, to read.

A name inside an archive is not to be trusted: :func:`safe_rel` refuses one
that is absolute, names a drive or climbs out with ``..``, and every target is
checked again to be inside the folder it was meant for.
"""
from __future__ import annotations

import os
import re
import shutil
import time
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple

from . import config, gamepack
from . import i18n as _i18n
from .logutil import file_op, log

PAGE = 200
#: rel -> (pack, the name inside it, size, from the mod's own packs)
Index = Dict[str, Tuple[gamepack.GamePack, str, int, bool]]

_BAD_CHARS = re.compile(r'[<>:"|?*\x00-\x1f]')
_DEVICES = re.compile(r"^(con|prn|aux|nul|com\d|lpt\d)(\.|$)", re.I)


class PackFilesError(ValueError):
    pass


def safe_rel(rel: str) -> Optional[str]:
    """``rel`` as a path that stays under the folder it is joined to, or None."""
    rel = (rel or "").replace("\\", "/")
    parts = rel.split("/")
    for part in parts:
        # "", "." and "..", and what Windows would quietly turn into them
        if not part or part.rstrip(" .") != part or _BAD_CHARS.search(part) or _DEVICES.match(part):
            return None
    return "/".join(parts)


def index(mod) -> Index:
    """Every file in the packs ``mod`` reads. The first pack that has a name
    wins, the mod's own before the game's, as :func:`gamepack.lookup` does."""
    out: Index = {}
    sources = []
    own = gamepack.own_prefix(mod)
    if own:
        sources.append((mod.root, own, True))
    root = gamepack.game_root_of(mod)
    if root is not None and not (own == "data/" and Path(root) == Path(mod.root)):
        sources.append((root, "data/", False))
    for root, prefix, is_own in sources:
        for pack in gamepack.packs(root):
            for name, entry in pack.entries.items():
                if not name.startswith(prefix):
                    continue
                rel = safe_rel(name[len(prefix):])
                if rel and rel not in out:
                    out[rel] = (pack, name, entry[2], is_own)
    return out


def _matching(idx: Index, q: str, folder: str) -> List[str]:
    words = (q or "").lower().replace("\\", "/").split()
    folder = (folder or "").strip("/").lower()
    under = folder + "/" if folder else ""
    return sorted(r for r in idx if r.startswith(under) and all(w in r for w in words))


def folders(idx: Index) -> List[str]:
    """The folders of the first two levels, for the filter."""
    seen = set()
    for rel in idx:
        parts = rel.split("/")[:-1]
        for depth in range(1, min(len(parts), 2) + 1):
            seen.add("/".join(parts[:depth]))
    return sorted(seen)


def listing(mod, q: str = "", folder: str = "", offset: int = 0) -> Dict:
    """One page of the list: never more than :data:`PAGE` rows."""
    idx = index(mod)
    rels = _matching(idx, q, folder)
    offset = max(0, offset)
    data = Path(mod.data)
    return {"total": len(idx), "count": len(rels), "bytes": sum(idx[r][2] for r in rels),
            "offset": offset, "folders": folders(idx),
            "rows": [{"rel": r, "size": idx[r][2], "own": idx[r][3], "have": (data / r).is_file()}
                     for r in rels[offset:offset + PAGE]]}


# ---------------------------------------------------------------------------
# what an unpack would do, and doing it

class Plan:
    def __init__(self, mod, base: Path, to_mod: bool):
        self.mod, self.base, self.to_mod = mod, base, to_mod
        #: (rel under base, size, a callable that reads the bytes)
        self.items: List[Tuple[str, int, Callable[[], bytes]]] = []
        self.replaced: List[str] = []
        self.skipped = 0
        self.bytes = 0
        self.errors: List[str] = []

    def add(self, rel: str, size: int, read: Callable[[], bytes], replace: bool) -> None:
        target = self.base / rel
        if target.is_dir() or (target.exists() and not replace):
            self.skipped += 1
            return
        if target.exists():
            self.replaced.append(rel)
        self.items.append((rel, size, read))
        self.bytes += size

    def check(self) -> "Plan":
        if not self.items and not self.errors:
            self.errors.append(_i18n.msg("eng.packfiles.nothing_to_unpack", "there is nothing to unpack: no file was picked, or every one is already there"))
        elif self.items:
            self._room(self.base, self.bytes)
            if self.to_mod and self.replaced:
                old = sum((self.base / r).stat().st_size for r in self.replaced)
                self._room(Path(config.BACKUP_DIR), old)
        return self

    def _room(self, where: Path, need: int) -> None:
        while not where.exists() and where != where.parent:
            where = where.parent
        free = shutil.disk_usage(where).free
        if need > free:
            self.errors.append(_i18n.msg("eng.packfiles.not_enough_space", "not enough space on the drive of {path}: {need} MB needed, {free} MB free",
                                         path=str(where), need=f"{need / 1048576:,.1f}", free=f"{free / 1048576:,.1f}"))

    def payload(self) -> Dict:
        return {"count": len(self.items), "bytes": self.bytes, "skipped": self.skipped,
                "replaced": len(self.replaced), "errors": list(self.errors),
                "files": [i[0] for i in self.items[:20]]}


def _inside(path: Path, folder: Path) -> bool:
    a = os.path.normcase(os.path.abspath(path))
    b = os.path.normcase(os.path.abspath(folder))
    return a == b or a.startswith(b + os.sep)


def plan(mod, rels=None, q: str = "", folder: str = "", everything: bool = False,
         dest: str = "", replace: bool = False) -> Plan:
    """The picked ``rels`` (or everything the filter shows) into the mod, or
    into ``<dest>/data/``."""
    idx = index(mod)
    if everything:
        picked = _matching(idx, q, folder)
    else:
        picked = [r for r in dict.fromkeys(rels or []) if r in idx]   # only names the packs hold
    if not dest:
        p = Plan(mod, Path(mod.data), True)
    else:
        out = Path(dest)
        p = Plan(mod, out / "data", False)
        game = gamepack.game_root_of(mod)
        if not out.is_absolute() or not out.is_dir():
            p.errors.append(_i18n.msg("eng.packfiles.not_a_folder", "{path} is not a folder", path=dest))
            return p
        # a mod or the game is changed through the Log, never through an export
        if _inside(out, mod.root) or _inside(p.base, mod.data) or (game is not None and _inside(out, game)):
            p.errors.append(_i18n.msg("eng.packfiles.folder_is_in_the_game", "choose a folder outside the game and the mod: unpack into the mod with its own button, which can be undone"))
            return p
    for rel in picked:
        pack, name, size, _own = idx[rel]
        p.add(rel, size, lambda pk=pack, n=name: pk.read(n), replace)
    return p.check()


def apply(p: Plan, report=None, cancelled=None) -> Dict:
    """Write the plan. Into a mod it is one Log record; a cancel or a failure
    part of the way puts every file back."""
    if p.errors or not p.items:
        raise PackFilesError("; ".join(p.errors))
    tid = config.new_transfer_id()
    backup_root = config.backup_root_for(tid)
    manifest: Dict[str, List[str]] = {"backed_up": [], "created": []}
    total, done = len(p.items), 0
    try:
        for i, (rel, _size, read) in enumerate(p.items):
            if cancelled and cancelled():
                raise PackFilesError(_i18n.msg("eng.packfiles.cancelled", "cancelled"))
            if report and i % 25 == 0:
                report(int(i * 100 / total), rel)
            target = p.base / rel
            if not _inside(target, p.base):
                continue
            data = read()
            target.parent.mkdir(parents=True, exist_ok=True)
            if p.to_mod:
                if target.exists():
                    bpath = backup_root / "data" / rel
                    bpath.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(target, bpath)
                    manifest["backed_up"].append(rel)
                    file_op("BACKUP", target, f"-> {bpath}")
                else:
                    manifest["created"].append(rel)
            target.write_bytes(data)
            file_op("WRITE", target, f"{len(data)} bytes (unpacked)")
            done += 1
    except BaseException:
        if p.to_mod:
            from . import transfer
            transfer._put_back(p.base, backup_root, manifest)
        raise
    if report:
        report(100, "")
    out: Dict = {"count": done, "bytes": p.bytes, "folder": str(p.base)}
    if p.to_mod:
        mod = p.mod
        label = p.items[0][0] if total == 1 else f"{done} files"
        rec = {
            "id": tid, "when": time.strftime("%Y-%m-%d %H:%M:%S"),
            "mode": "packfiles", "action": "unpack",
            "source": mod.name, "source_root": str(mod.root),
            "dest": mod.name, "dest_root": str(mod.root),
            "unit_type": label, "resolved_type": label,
            "options": {"files": done}, "applied": True, "undone": False, "note": "",
            "summary": _i18n.msg("eng.packfiles.unpacked_into", "unpacked {n} file(s) from the packs into {name}", n=done, name=mod.name),
            "warnings": [], "manifest": manifest, "backup_root": str(backup_root),
        }
        config.append_log(rec)
        log.info("UNPACK %d file(s) into %s, id=%s", done, mod.name, tid)
        out.update(id=tid, record=rec)
    else:
        log.info("UNPACK %d file(s) to %s", done, p.base)
    return out


# ---------------------------------------------------------------------------
# one named file: a faction's symbol or logo

_TEXTURE_REF = re.compile(rb"[\w#\\/. -]+\.(?:tga|dds|texture)", re.I)


def cas_textures(cas: bytes, rel: str) -> List[str]:
    """The textures a ``.cas`` names, as paths beside it under ``data/``."""
    folder = rel.replace("\\", "/").rsplit("/", 1)[0] + "/" if "/" in rel.replace("\\", "/") else ""
    out = []
    for ref in _TEXTURE_REF.findall(cas):
        out.append(folder + ref.decode("latin-1").replace("\\", "/").strip().lstrip("/"))
    return list(dict.fromkeys(out))


def find(rel: str, mod) -> Tuple[str, str, Optional[Path]]:
    """``(name, where, path)`` for ``data/<rel>`` as the game finds it for
    ``mod``: under its own name, or as the ``.dds`` kept beside it. ``where``
    is :func:`gamepack.lookup`'s, ``""`` when nothing has it; ``path`` is read
    out of a pack only for a file the mod does not already have."""
    rel = (rel or "").replace("\\", "/").strip().lstrip("/")
    if rel.lower().startswith("data/"):
        rel = rel[5:]
    if rel:
        for name in (rel, rel + ".dds"):
            where = gamepack.lookup(name, mod, as_path=False)[1]
            if where:
                path = None if where == gamepack.MOD else gamepack.lookup(name, mod)[0]
                return name, where, path
    return rel, "", None


def where_of(rel: str, mod) -> str:
    """``mod``, ``modpack``, ``game``, ``pack`` or ``""``; reads nothing out."""
    rel = (rel or "").replace("\\", "/").strip()
    if not rel:
        return ""
    for name in (rel, rel + ".dds"):
        where = gamepack.lookup(name, mod, as_path=False)[1]
        if where:
            return where
    return ""


def plan_file(mod, rel: str) -> Plan:
    """``data/<rel>`` into the mod, and the textures a ``.cas`` names that the
    mod does not have. Nothing already there is replaced."""
    p = Plan(mod, Path(mod.data), True)

    def add(name: str, path: Path) -> None:
        clean = safe_rel(name)
        if clean:
            p.add(clean, path.stat().st_size, path.read_bytes, False)

    name, where, path = find(rel, mod)
    if not where:
        p.errors.append(_i18n.msg("eng.packfiles.not_found_anywhere", "data/{rel} is not in the mod, its packs or the game's", rel=name))
        return p
    if where == gamepack.MOD:
        cas = Path(mod.data) / name
    else:
        cas = path
        add(name, path)
    if name.lower().endswith(".cas"):
        for ref in cas_textures(cas.read_bytes(), name):
            tex, tex_where, tex_path = find(ref, mod)
            if tex_where and tex_where != gamepack.MOD:
                add(tex, tex_path)
    return p.check()


# ---------------------------------------------------------------------------
# the page

def service(registry, action: str, body: Dict, report=None, cancelled=None) -> Dict:
    """``/api/packfiles/<action>`` (list, plan, apply, file)."""
    name = str(body.get("mod") or "")
    if name not in registry.names():
        return {"error": _i18n.msg("eng.packfiles.unknown_mod", "unknown mod")}
    mod = registry.describe(name)
    try:
        if action == "list":
            return listing(mod, str(body.get("q") or ""), str(body.get("folder") or ""),
                           int(body.get("offset") or 0))
        dest = str(body.get("dest") or "")
        if action in ("apply", "file") and not dest and (
                registry.is_pack(name) or registry.is_library(name)
                or (registry.is_base(name) and registry.base_locked())):
            return {"error": _i18n.msg("eng.packfiles.read_only", "{name} is read only: unpack into a mod or a folder", name=name)}
        if action == "file":
            p = plan_file(mod, str(body.get("rel") or ""))
        else:
            p = plan(mod, body.get("rels"), str(body.get("q") or ""), str(body.get("folder") or ""),
                     bool(body.get("all")), dest, bool(body.get("replace")))
        if action == "plan" or p.errors:
            out = {"plan": p.payload()}
            if p.errors:
                out["error"] = "; ".join(p.errors)
            return out
        out = apply(p, report, cancelled)
        if p.to_mod:
            registry.invalidate(name)
        return out
    except (OSError, ValueError) as e:           # PackError and PackFilesError too
        return {"error": str(e)}
