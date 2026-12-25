"""The unit library: a mod's units kept without the mod (136).

A mod is tens of gigabytes, and what somebody wants out of an old one is its
units. A library copy holds what a unit can need and nothing else, laid out as a
mod is, so the toolkit opens it as one: a source for Unit Transfer and something
to look through, never a place to write (:mod:`modfork`'s guard refuses it).

**What is kept**: every text file at the top of ``data/`` and in ``data/text``;
every file a battle model, a mount, an engine, a projectile or a banner names; the
unit cards, sprites, animations, engine and missile art, and the voice recordings;
the M2TWEOP unit files. A packed Kingdoms campaign's are read out of its packs.
What the base game has is left out, since the game stays.

**Links, not copies, where the disk allows it.** Art goes in as hard links (one file
with two names), as *New mod folder from this one* does: the library then costs next
to nothing beside the mod, and keeps its files when the mod is deleted. Text is
always copied. The toolkit gives a linked file its own copy before writing to it;
another program that writes into the mod's file in place would change both, and a
check says so. *Full copies* is there for that.

**Checked twice.** The copy is built in a folder of its own, every planned file is
looked for at its size, and then the mod is asked again, the way Transfer asks it,
for every model file and card its units have. Only then does it take the old copy's
place. Nothing here ever deletes a mod.

The idea, the folder list and the second check are M2EX Total Mod's
(``unitlib/plan.py``, ``gather.py`` and ``audit.py``, MIT).
"""
from __future__ import annotations

import json
import os
import re
import shutil
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple

from . import config, eop, gamepack, modflags
from . import i18n as _i18n
from .logutil import log
from .mod import Mod

MARKER = "library.json"
FILES = "library_files.json"
SUFFIX = "_library"
_BUILD, _OLD = ".gathering_", ".old_"
#: the disk is never filled to the last byte
ROOM = 1 << 30

TEXT = (".txt", ".xml", ".modeldb", ".json", ".bin")
#: read for the files they name; the rest of data/'s text names none a unit needs
NAMING = re.compile(r"descr_(mount|projectile|engine|mounted_engine|animals|effects?|area_effects|"
                    r"banners|model_battle)\w*\.(txt|xml)$", re.I)
FOLDERS = ("ui/units/", "ui/unit_info/", "unit_sprites/", "animations/", "siege_engines/", "models_missile/",
           "models_engine/", "models_effects/", "overlaytextures/", "banners/", "text/")
_NAMED = re.compile(r"[A-Za-z0-9_./\\#-]+\.(?:mesh|cas|cmi|texture|dds|tga|evt|spr|xml|txt|"
                    r"modelreferencepoints|modeltraversablenetwork)\b", re.I)
_LENGTH = re.compile(r"(\d+) ")
_PAGE = re.compile(r"_\d{3}\.(texture|dds)$", re.I)
#: a file missing under the name written is there under one of these
SIBLINGS = {".texture": (".dds",), ".dds": (".texture",), ".tga": (".tga.dds", ".dds"), ".cas": (".cmi",)}


class LibraryError(ValueError):
    """A copy refused, in words for the person."""


@dataclass
class Item:
    rel: str                                 # under the mod's folder, as it is written
    size: int
    src: str = ""                            # the loose file, or
    pack: Optional[gamepack.GamePack] = None  # the pack holding it as
    entry: str = ""                          # this name

    @property
    def copied(self) -> bool:
        return self.pack is not None or self.rel.lower().endswith(TEXT)


@dataclass
class Plan:
    mod: Mod
    items: Dict[str, Item] = field(default_factory=dict)      # by lower-case rel
    #: files the mod names and neither it nor the base game has
    lost: List[str] = field(default_factory=list)

    def bytes(self, copied_only: bool = False) -> int:
        return sum(i.size for i in self.items.values() if i.copied or not copied_only)


# ---- where it is ---------------------------------------------------------

def folder() -> Optional[Path]:
    """The library's folder: the one in Settings, else ``UnitLibrary`` in the
    game's own folder, beside ``mods`` and on the same disk, so links work."""
    saved = config.load_settings().get("library_dir")
    if saved:
        return Path(saved)
    root = config.get_med2_root()
    if not root:
        return None
    root = Path(root)
    return (root.parent if root.name.lower() == "mods" else root) / "UnitLibrary"


def info(root) -> Optional[dict]:
    try:
        got = json.loads((Path(root) / MARKER).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return got if isinstance(got, dict) else None


def copies() -> Dict[str, Path]:
    """``{folder name: folder}`` of every library copy."""
    top = folder()
    if top is None or not top.is_dir():
        return {}
    return {p.name: p for p in sorted(top.iterdir())
            if not p.name.startswith(".") and (p / MARKER).is_file() and (p / "data").is_dir()}


# ---- what a unit needs ---------------------------------------------------

def _norm(rel: str) -> str:
    r = rel.strip().strip('"').replace("\\", "/").lstrip("/").lower()
    r = re.sub(r"^mods/[^/]+/data/", "", r)
    return r[5:] if r.startswith("data/") else r


def _model_paths(mod: Mod) -> set:
    """Every file the battle models name, a broken entry's too: each string in a
    modeldb is ``<length> <text>``, which needs no entry around it to be read."""
    out = {_norm(rel) for e in mod.model_view.entries for rel in e.mesh_files() + e.texture_files() if rel}
    if getattr(mod.model_view, "skipped", None):
        text = mod.modeldb_path.read_text(encoding="latin-1")
        for m in _LENGTH.finditer(text):
            n = int(m.group(1))
            word = text[m.end():m.end() + n] if 4 < n < 400 else ""
            if len(word) == n and "\n" not in word and word.lower().endswith((".mesh", ".texture", ".dds", ".spr")):
                out.add(_norm(word))
    return {r for r in out if r and ".." not in r.split("/")}


def plan(mod: Mod, progress: Optional[Callable[[int, str], None]] = None) -> Plan:
    say = progress or (lambda pct, label: None)
    p, data = Plan(mod), Path(mod.data)
    prefix = gamepack.own_prefix(mod)
    packed: Dict[str, Tuple[gamepack.GamePack, str]] = {}
    for pack in (gamepack.packs(mod.root) if prefix else ()):
        for name in pack.entries:
            if name.startswith(prefix):
                packed.setdefault(name[len(prefix):], (pack, name))

    def take(rel: str) -> bool:
        key = rel.lower()
        if "data/" + key in p.items:
            return True
        loose = data / rel
        if loose.is_file():
            p.items["data/" + key] = Item("data/" + rel, loose.stat().st_size, src=str(loose))
        elif key in packed:
            pack, name = packed[key]
            p.items["data/" + key] = Item("data/" + rel, pack.size_of(name), pack=pack, entry=name)
        else:
            return False
        return True

    say(3, "text")
    for f in sorted(data.iterdir()) if data.is_dir() else ():
        if f.is_file() and f.suffix.lower() in TEXT:
            take(f.name)
    for key in packed:
        if ("/" not in key and key.endswith(TEXT)) or key.startswith(FOLDERS):
            take(key)
    take("unit_models/battle_models.modeldb")
    for n, top in enumerate(FOLDERS):
        say(5 + 4 * n, top)
        for d, _dirs, names in os.walk(data / top):
            for name in names:
                take((Path(d) / name).relative_to(data).as_posix())
    # the voices: the packed recordings and any loose ones; music and effects stay
    for d, _dirs, names in os.walk(data / "sounds"):
        for name in names:
            rel = (Path(d) / name).relative_to(data).as_posix()
            if re.match(r"sounds/(voice|events\.)", rel, re.I):
                take(rel)

    say(55, "models")
    named = _model_paths(mod)
    for key in list(p.items):
        if key.count("/") == 1 and NAMING.match(key[5:]):
            it = p.items[key]
            text = (it.pack.read(it.entry) if it.pack else Path(it.src).read_bytes()).decode("latin-1")
            named |= {_norm(m) for m in _NAMED.findall(text)}
    lost = []
    for n, rel in enumerate(sorted(named)):
        if not n % 2000:
            say(60 + 35 * n // max(1, len(named)), rel)
        stem, dot, ext = rel.rpartition(".")
        hit = take(rel)
        for other in SIBLINGS.get(dot + ext, ()):
            hit = take(stem + other) or hit
        if ext == "spr" and hit and not rel.startswith("unit_sprites/"):
            home = data / rel.rpartition("/")[0]
            for f in home.glob(Path(stem).name + "_*") if home.is_dir() else ():
                if _PAGE.search(f.name):
                    take(f.relative_to(data).as_posix())
        if not hit and "/" in rel and not gamepack.exists(rel, mod):
            lost.append(rel)
    p.lost = lost
    for f in eop.unit_files(mod):
        f = Path(f)
        if f.is_file() and Path(mod.root).resolve() in f.resolve().parents:
            rel = f.resolve().relative_to(Path(mod.root).resolve()).as_posix()
            p.items[rel.lower()] = Item(rel, f.stat().st_size, src=str(f))
    return p


def payload(mod: Mod, p: Plan) -> dict:
    """What gathering would keep, for the dialog."""
    top = folder()
    near = next((x for x in [top, *top.parents] if x.is_dir()), None) if top else None
    links = near is not None and os.stat(near).st_dev == os.stat(mod.root).st_dev
    have = top / (mod.name + SUFFIX) if top else None
    return {"mod": mod.name, "folder": str(top or ""), "units": len(mod.edu.units), "files": len(p.items),
            "bytes": p.bytes(), "bytes_copied": p.bytes(copied_only=links), "links": links,
            "free": shutil.disk_usage(near).free if near else 0, "lost": len(p.lost),
            "already": info(have) if have else None}


# ---- gathering -----------------------------------------------------------

def _rmtree(p: Path) -> None:
    """A folder of the library's own. A hard link gone takes nothing with it."""
    if p.is_dir():
        shutil.rmtree(p)


def _missing(root: Path, sizes: Dict[str, int]) -> List[str]:
    bad = []
    for rel, size in sizes.items():
        try:
            if (root / rel).stat().st_size != size:
                bad.append(rel)
        except OSError:
            bad.append(rel)
    return bad


def _audit(mod: Mod, copy: Mod) -> List[str]:
    """What ``mod`` has for its units and ``copy`` has not, asked of both the
    way Transfer asks, not off the plan."""
    out: List[str] = []
    ours = {u.type: u for u in copy.edu.units}
    for u in mod.edu.units:
        if u.type not in ours:
            out.append(u.type)
            continue
        for find in ("find_unit_card", "find_unit_info"):
            a = getattr(mod, find)(u)
            if a is not None and Path(mod.data) in Path(a).parents and getattr(copy, find)(ours[u.type]) is None:
                out.append(f"{u.type}: {Path(a).name}")
    theirs = copy.model_view.by_name()
    for name, e in mod.model_view.by_name().items():
        if name not in theirs:
            out.append(name)
            continue
        for rel in e.mesh_files() + e.texture_files():
            if rel and gamepack.exists(rel, mod) in (gamepack.MOD, gamepack.MODPACK) and not (Path(copy.data) / rel).is_file():
                out.append(rel)
    return out


def gather(mod: Mod, full: bool = False, progress: Optional[Callable[[int, str], None]] = None,
           p: Optional[Plan] = None) -> dict:
    """Keep ``mod``'s units: build the copy, check it, and put it in place."""
    say = progress or (lambda pct, label: None)
    top = folder()
    if top is None:
        raise LibraryError(_i18n.msg("eng.unitlib.no_folder", "set the Medieval II folder first, so the library has a place"))
    if info(mod.root):
        raise LibraryError(_i18n.msg("eng.unitlib.is_a_copy", "{mod} is a library copy already", mod=mod.name))
    p = p or plan(mod, lambda pct, label: say(pct * 2 // 5, label))
    shape = payload(mod, p)
    need = p.bytes(copied_only=shape["links"] and not full)
    if need + ROOM > shape["free"]:
        raise LibraryError(_i18n.msg("eng.unitlib.no_room", "{need} GB would be copied and {free} GB is free on that disk; 1 GB is always left", need=f"{need / 1e9:.1f}", free=f"{shape['free'] / 1e9:.1f}"))
    name = mod.name + SUFFIX
    tmp, final, old = top / (_BUILD + name), top / name, top / (_OLD + name)
    _rmtree(tmp)
    sizes: Dict[str, int] = {}
    linked = 0
    try:
        for n, it in enumerate(p.items.values()):
            if not n % 500:
                say(40 + 45 * n // max(1, len(p.items)), it.rel)
            out = tmp / it.rel
            out.parent.mkdir(parents=True, exist_ok=True)
            if it.pack is not None:
                out.write_bytes(it.pack.read(it.entry))
            else:
                done = False
                if not full and shape["links"] and not it.copied:
                    try:
                        os.link(it.src, out)
                        done, linked = True, linked + 1
                    except OSError:
                        pass                   # this disk or this file takes no link
                if not done:
                    shutil.copy2(it.src, out)
            sizes[it.rel] = it.size
        say(86, "checking")
        bad = _missing(tmp, sizes) or _audit(mod, Mod(tmp))
        if bad:
            raise LibraryError(_i18n.msg("eng.unitlib.not_whole", "the copy is not whole ({n} missing: {names}), so it was not kept", n=len(bad), names=", ".join(bad[:4])))
        meta = {"source": mod.name, "source_root": str(mod.root), "gathered": time.strftime("%Y-%m-%d %H:%M"),
                "units": len(mod.edu.units), "files": len(sizes), "bytes": p.bytes(), "linked": linked, "lost": len(p.lost)}
        (tmp / FILES).write_text(json.dumps(sizes), encoding="utf-8")
        (tmp / MARKER).write_text(json.dumps(meta, indent=1), encoding="utf-8")
        _rmtree(old)
        if final.is_dir():
            config.replace(final, old)
        try:
            config.replace(tmp, final)
        except OSError:
            if old.is_dir():
                config.replace(old, final)         # the copy there was, back in its place
            raise
    except BaseException:
        _rmtree(tmp)
        raise
    _rmtree(old)
    if modflags.is_m2ex(mod):
        modflags.set_m2ex(final, True)
    log.info("LIBRARY kept %s: %d units, %d files (%d linked) -> %s", mod.name, meta["units"], len(sizes), linked, final)
    say(100, "done")
    return dict(meta, name=name, root=str(final))


def check(name: str) -> dict:
    """Is every file of a copy still there, at the size it was kept at?"""
    root = copies().get(name)
    if root is None:
        raise LibraryError(_i18n.msg("eng.unitlib.no_copy", "there is no library copy called {name}", name=name))
    try:
        sizes = json.loads((root / FILES).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise LibraryError(_i18n.msg("eng.unitlib.no_list", "{name} has no list of its files; gather it again", name=name)) from None
    return {"name": name, "files": len(sizes), "changed": _missing(root, sizes)}


def remove(name: str) -> dict:
    """Delete one library copy. Only ever a folder this module made."""
    root = copies().get(name)
    if root is None:
        raise LibraryError(_i18n.msg("eng.unitlib.no_copy", "there is no library copy called {name}", name=name))
    meta = info(root)
    _rmtree(root)
    log.info("LIBRARY removed %s", root)
    return {"removed": name, "source": meta.get("source", ""), "source_there": Path(meta.get("source_root", "")).is_dir()}
