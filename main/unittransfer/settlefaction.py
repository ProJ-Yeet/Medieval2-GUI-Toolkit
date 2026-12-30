"""The settlements a faction fights in on the battle map (Discord, 2026-12-26).

A new faction of the eastern European culture gets northern European towns: the
game has no eastern European ones and hands that culture the northern set, and
Greek the southern. What tells two factions of one culture apart is a small
``.worldpkgdesc`` file per settlement, which names a culture, a kind (``city``),
a faction, and the ``.world`` file to load. Several may name the same ``.world``,
so a faction is given another's towns with a few hundred bytes each and no model
copied.

How the game picks, which :func:`_pick` follows:

* it asks by the culture and the faction that **built the settlement's present
  level** (``faction_creator`` in ``descr_strat.txt``), not by its owner;
* first a file for that faction, then one of that culture for anybody - and
  there the first in the list wins, **whoever it was made for**. The list is the
  base game's files, then the mod's, each by path;
* so a file added here goes in a folder that sorts last (:data:`FOLDER`), and
  :func:`plan` compares every other faction before and after: one that would get
  other towns than it has is given files of its own that keep them.

Forts are left alone: they are asked for by a variant too, and the base game's
name none, so a faction's own would be handed to every other faction.

Two more things go by the faction that built the level, each a folder with its
name (napoleon6978, Discord, 2026-12-30): the textures of its walls and houses
in battle (:data:`WALLS`), and the settlement's models on the campaign map
(:data:`MAPS`), whose files are called like the model ``descr_cultures.txt``
gives the faction's culture for that level. They come along with a faction's set.
"""
from __future__ import annotations

import filecmp
import re
import struct
import time
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Tuple

from . import config, gamepack, minorfiles, transfer
from . import i18n as _i18n
from . import keyblock as kb
from .logutil import file_op, log
from .settlestretch import _Writer

FOLDER = "settlements/zz_by_faction"
LIST_FILE = "packagedb.txt"
EXT = ".worldpkgdesc"
WALLS, MAPS = "blockset/textures/faction_variations", "models_strat/residences/faction_variants"
_LOOK_EXT = (".texture", ".dds", ".tga", ".cas")
#: the kinds a faction can have its own of, the small ones first
KINDS = ("village", "small_town", "large_town", "city", "large_city", "huge_city",
         "wooden_castle", "stone_keep", "castle", "large_castle", "fortress")
#: what the game does with two cultures that have no settlements of their own;
#: M2EX lets descr_cultures.txt say it for any culture (``package_mapping``)
STAND_IN = {"eastern_european": "northern_european", "greek": "southern_european"}
_MAGIC = b"\x16\0\0\0serialization::archive"
_HEAD = 37                      # the archive's own header, the same in every file
_LISTED = re.compile(r"^\s*(\.[\\/])?settlements[\\/]?\s*(;.*)?$", re.I | re.M)


class LookError(ValueError):
    pass


@dataclass(frozen=True)
class Desc:
    name: str
    category: str
    world: str
    params: Tuple[Tuple[str, str], ...]
    head: bytes = field(repr=False, default=b"")
    rel: str = ""               # under data/
    own: bool = False           # the mod's, not the base game's

    def get(self, key: str) -> str:
        return dict(self.params).get(key, "").lower()

    @property
    def faction(self) -> str:
        """The faction it is for, "" when it is for anybody."""
        f = self.get("faction")
        return "" if f == "any" else f


def parse(raw: bytes, rel: str = "", own: bool = False) -> Optional[Desc]:
    """One ``.worldpkgdesc``; None for one that is not a settlement's, or is broken."""
    if not raw.startswith(_MAGIC):
        return None
    at = _HEAD

    def text() -> str:
        nonlocal at
        n = struct.unpack_from("<I", raw, at)[0]
        if at + 4 + n > len(raw):
            raise ValueError
        s = raw[at + 4:at + 4 + n].decode("latin-1")
        at += 4 + n
        return s

    try:
        name, category = text(), text()
        if category.lower() != "settlement":
            return None
        at += 2
        world = text()
        count = struct.unpack_from("<I", raw, at + 2)[0]
        at += 8
        params = tuple((text(), text()) for _ in range(count))
    except (ValueError, struct.error):
        return None
    return Desc(name, category, world, params, raw[:_HEAD], rel, own)


def render(d: Desc) -> bytes:
    def text(s: str) -> bytes:
        b = s.encode("latin-1")
        return struct.pack("<I", len(b)) + b
    return (d.head + text(d.name) + text(d.category) + b"\0\0" + text(d.world) + b"\0\0"
            + struct.pack("<I", len(d.params)) + b"\0\0" + b"".join(text(k) + text(v) for k, v in d.params))


def _packed(root, prefix: str, own: bool) -> Dict[str, Desc]:
    out = {}
    for pack in reversed(gamepack.packs(root)):
        for name in pack.entries:
            if name.startswith(prefix + "settlements/") and name.endswith(EXT):
                d = parse(pack.read(name), name[len(prefix):], own)
                if d:
                    out[d.rel] = d
    return out


def _loose(data: Path, own: bool) -> Dict[str, Desc]:
    out = {}
    root = data / "settlements"
    for p in root.rglob("*" + EXT) if root.is_dir() else ():
        d = parse(p.read_bytes(), p.relative_to(data).as_posix(), own)
        if d:
            out[d.rel.lower()] = d
    return out


def descs(mod) -> List[Desc]:
    """Every settlement the game would list for ``mod``, in its order."""
    game = gamepack.game_root_of(mod)
    base: Dict[str, Desc] = {}
    if game and Path(game) != Path(mod.root):
        base = {**_packed(game, "data/", False), **_loose(Path(game) / "data", False)}
    prefix = gamepack.own_prefix(mod)
    mine = {**(_packed(mod.root, prefix, True) if prefix else {}), **_loose(Path(mod.data), True)}
    return [base[k] for k in sorted(base)] + [mine[k] for k in sorted(mine)]


def _asked(mod) -> Dict[str, str]:
    """``{culture: the culture its battle settlements are looked up by}``."""
    out = dict(STAND_IN)
    if getattr(mod, "m2ex", False):
        path = gamepack.file_for(minorfiles.CULTURES_REL, mod)
        if path.is_file():
            for c in minorfiles.parse_cultures(kb.read_text(path, minorfiles.ENCODING)).cultures:
                if c.values.get("package_mapping"):
                    out[c.name.lower()] = c.values["package_mapping"].lower()
    return out


def _factions(mod) -> Dict[str, Tuple[str, str]]:
    """``{faction: (its culture, the culture asked for)}``."""
    asked = _asked(mod)
    return {f.lower(): ((c or "").lower(), asked.get((c or "").lower(), (c or "").lower()))
            for f, c in (mod.faction_cultures or {}).items()}


def _pick(rows: Iterable[Desc], culture: str, faction: str, kind: str, env: str = "generic") -> Optional[Desc]:
    mine = [d for d in rows if d.get("culture") == culture and d.get("type") == kind]
    for want in (env, "generic"):
        for d in mine:
            if d.faction == faction and d.get("environment") == want:
                return d
    return next((d for d in mine if d.get("environment") == "generic"), None)


def _sets(rows: List[Desc]) -> Dict[Tuple[str, str], Dict[Tuple[str, str], Desc]]:
    """``{(culture, faction or ""): {(kind, environment): settlement}}``."""
    out: Dict[Tuple[str, str], Dict[Tuple[str, str], Desc]] = {}
    for d in rows:
        if d.get("type") in KINDS and d.get("culture"):
            out.setdefault((d.get("culture"), d.faction), {}).setdefault(
                (d.get("type"), d.get("environment") or "generic"), d)
    return out


def _stem(world: str) -> str:
    return world.replace("\\", "/").rsplit("/", 1)[-1].rsplit(".", 1)[0]


def _looks(mod) -> Dict[str, set]:
    """``{faction: its files in WALLS and MAPS}``, under ``data/`` and lower case."""
    game, prefix = gamepack.game_root_of(mod), gamepack.own_prefix(mod)
    names = set()
    if game and Path(game) != Path(mod.root):
        names |= gamepack.names_under(game, (WALLS, MAPS))
    if prefix:
        names |= gamepack.names_under(mod.root, (WALLS, MAPS), prefix)
    for head in (WALLS, MAPS):
        root = Path(mod.data) / head
        names |= {f.relative_to(mod.data).as_posix().lower() for f in (root.rglob("*") if root.is_dir() else ()) if f.is_file()}
    out: Dict[str, set] = {}
    for n in names:
        faction, _, rest = n[len(WALLS if n.startswith(WALLS) else MAPS) + 1:].partition("/")
        if rest and n.endswith(_LOOK_EXT):
            out.setdefault(faction, set()).add(n)
    return out


def _map_models(mod) -> Dict[str, Dict[str, str]]:
    """``{culture: {level: the file name of its model on the campaign map}}``."""
    path = gamepack.file_for(minorfiles.CULTURES_REL, mod)
    if not path.is_file():
        return {}
    return {c.name.lower(): {lv.name: lv.model.replace("\\", "/").rsplit("/", 1)[-1].lower() for lv in c.levels if lv.model}
            for c in minorfiles.parse_cultures(kb.read_text(path, minorfiles.ENCODING)).cultures}


def view(mod) -> dict:
    """What every faction fights in now, and the sets there are to give it."""
    rows, facs = descs(mod), _factions(mod)
    sets = _sets(rows)
    out = []
    for f, (culture, asked) in sorted(facs.items()):
        got = {k: _pick(rows, asked, f, k) for k in KINDS}
        out.append({"faction": f, "culture": culture, "asked": asked,
                    "own": sum(1 for d in got.values() if d and d.faction == f),
                    "towns": [{"kind": k, "world": _stem(d.world) if d else "",
                               "from": (d.faction or "any") if d else ""} for k, d in got.items()]})
    return {"mod": mod.name, "factions": out,
            "sets": [{"culture": c, "faction": f, "kinds": sorted({k for k, _e in s}, key=KINDS.index)}
                     for (c, f), s in sorted(sets.items())]}


@dataclass
class LookPlan:
    mod: object
    rows: List[dict] = field(default_factory=list)
    writes: List[Tuple[str, bytes]] = field(default_factory=list)
    copies: List[Tuple[str, Path]] = field(default_factory=list)   # wall textures and map models, and where from
    drops: List[str] = field(default_factory=list)     # copies an earlier set brought, which this one has not
    kept: List[str] = field(default_factory=list)      # other factions given files that keep their towns
    warnings: List[str] = field(default_factory=list)

    def payload(self) -> dict:
        return {"mod": self.mod.name, "rows": self.rows, "files": [r for r, _ in self.writes],
                "looks": len(self.copies), "dropped": len(self.drops), "kept": self.kept, "warnings": self.warnings}


def _has_all(mod, names: List[str], files: List[str]) -> bool:
    """Whether each of the mod's ``files`` is, byte for byte, one of ``names``."""
    if len(names) < len(files):
        return False
    theirs = [f for f in (gamepack.lookup(n, mod)[0] for n in names) if f]
    return all(any(o.stat().st_size == f.stat().st_size and filecmp.cmp(o, f, shallow=False) for o in theirs)
               for f in (Path(mod.data) / n for n in files))


def _plan_looks(p: LookPlan, row: dict, looks: Dict[str, set], models: Dict[str, Dict[str, str]],
                cultures: Tuple[str, str]) -> None:
    """The wall textures and map models of the faction a set was made for."""
    mod, faction, source = p.mod, row["faction"], row["from"]
    have, mine = looks.get(source, set()) if source else set(), looks.get(faction, set())
    want = {n.replace(f"/{source}/", f"/{faction}/", 1): n for n in have}
    # each culture calls a level's model by a name of its own
    theirs, ours = (models.get(c, {}) for c in cultures)
    for level, name in theirs.items():
        if f"{MAPS}/{source}/{name}" in have and level in ours:
            want[f"{MAPS}/{faction}/{ours[level]}"] = f"{MAPS}/{source}/{name}"
    row["walls"] = sum(1 for n in want if n.startswith(WALLS))
    row["map"] = sum(1 for n in want if n.endswith(".cas"))
    for rel, n in sorted(want.items()):
        src, now = gamepack.lookup(n, mod)[0], Path(mod.data) / rel
        if src and not (now.is_file() and filecmp.cmp(src, now, shallow=False)):
            p.copies.append((rel, src))
    # What is left of another set is taken away: a folder's files that one other faction has
    # every one of. Less than all is no copy: a mod's factions share textures, and a model
    # only this one has needs them.
    kept = []
    for head in (WALLS, MAPS):
        left = [n for n in sorted(mine - set(want)) if n.startswith(head) and (Path(mod.data) / n).is_file()]
        if left and any(_has_all(mod, [n for n in names if n.startswith(head)], left)
                        for who, names in looks.items() if who != faction):
            p.drops += left
        else:
            kept += left
    if kept:
        p.warnings.append(_i18n.msg("eng.settlefaction.own_look", "{faction} keeps {n} wall textures or campaign map models of its own, which this set has no others for: {files}",
                                    faction=faction, n=len(kept), files=", ".join(kept[:3]) + (" ..." if len(kept) > 3 else "")))


def plan(mod, changes: Dict[str, dict], looks: bool = True) -> LookPlan:
    """Give each faction in ``changes`` the set ``{"culture", "faction"}`` names
    (``faction`` "" for the towns that culture shares), and with ``looks`` the wall
    textures and campaign map models of the faction it was made for."""
    p = LookPlan(mod)
    before, facs = descs(mod), _factions(mod)
    sets, now = _sets(before), list(before)
    todo: Dict[str, Desc] = {}
    art, models = (_looks(mod), _map_models(mod)) if looks else ({}, {})

    def put(d: Desc) -> None:
        todo[d.rel] = d
        for i, x in enumerate(now):
            if x.own and x.rel.lower() == d.rel.lower():
                now[i] = d
                return
        now.append(d)           # FOLDER sorts last, so it joins the end of the list

    def own_file(faction: str, culture: str, kind: str, env: str, src: Desc) -> Desc:
        params = dict(src.params, culture=culture, faction=faction, type=kind, environment=env)
        tail = "" if env == "generic" else f"_{env}"
        return replace(src, name=f"{_stem(src.world)}_{faction}", params=tuple(sorted(params.items())), own=True,
                       rel=f"{FOLDER}/{faction}/{kind}{tail}{EXT}")

    for faction, want in changes.items():
        faction = faction.lower()
        if faction not in facs:
            raise LookError(_i18n.msg("eng.settlefaction.no_faction", "{mod} has no faction {faction}",
                                      mod=mod.name, faction=faction))
        key = ((want.get("culture") or "").lower(), (want.get("faction") or "").lower())
        source = sets.get(key)
        if not source:
            raise LookError(_i18n.msg("eng.settlefaction.no_set", "{mod} has no such set of battle settlements",
                                      mod=mod.name))
        culture, given, missing = facs[faction][1], [], []
        for kind in KINDS:
            src = {e: d for (k, e), d in source.items() if k == kind}
            gone = [d for d in src.values() if not gamepack.exists(d.world, mod)]
            for d in gone:
                p.warnings.append(_i18n.msg("eng.settlefaction.no_world", "{file} names {world}, which is in neither the mod nor the game, so it is left out",
                                            file=d.rel, world=d.world))
            src = {e: d for e, d in src.items() if d not in gone}
            if not src:
                missing.append(kind)
                continue
            given.append(kind)
            # a faction that has files of its own keeps them, naming other towns
            mine = [d for d in now if d.own and d.faction == faction and d.get("culture") == culture
                    and d.get("type") == kind]
            for d in mine:
                new = src.get(d.get("environment")) or src.get("generic") or next(iter(src.values()))
                if new.world.lower() != d.world.lower():
                    put(replace(d, world=new.world))
            has = {d.get("environment") for d in mine}
            for env, d in src.items():
                if env not in has:
                    put(own_file(faction, culture, kind, env, d))
        p.rows.append({"faction": faction, "culture": key[0], "from": key[1], "given": given, "missing": missing})
        if looks:
            _plan_looks(p, p.rows[-1], art, models, (facs.get(key[1], ("", ""))[0], facs[faction][0]))

    # nobody else's towns may change: pin the ones that would
    changed = {f.lower() for f in changes}
    envs = sorted({d.get("environment") or "generic" for d in now})
    for f, (_c, asked) in sorted(facs.items()):
        if f in changed:
            continue
        for kind in KINDS:
            for env in envs:
                was, new = _pick(before, asked, f, kind, env), _pick(now, asked, f, kind, env)
                if was and new and was.world.lower() != new.world.lower():
                    put(own_file(f, asked, kind, env, was))
                    if f not in p.kept:
                        p.kept.append(f)
    p.writes = [(rel, render(d)) for rel, d in sorted(todo.items())]
    if p.writes:
        # the original game looks through a mod's settlements only when the mod
        # has this list of folders itself
        path, _where = gamepack.lookup(LIST_FILE, mod)
        text = path.read_bytes().decode("latin-1") if path else ""
        listed = bool(_LISTED.search(text))
        if not listed or not ((Path(mod.data) / LIST_FILE).is_file() or gamepack.own_packed(LIST_FILE, mod, False)[1]):
            if not listed:
                text = (text.rstrip("\r\n") + "\r\n" if text.strip() else "") + ".\\settlements\r\n"
            p.writes.append((LIST_FILE, text.encode("latin-1")))
    return p


def apply(p: LookPlan) -> dict:
    """The files written as one job, with one Undo."""
    mod = p.mod
    if not (p.writes or p.copies or p.drops):
        raise LookError(_i18n.msg("eng.settlefaction.nothing", "these factions fight in those settlements already"))
    tid = config.new_transfer_id()
    w = _Writer(mod, tid)
    try:
        # read first: one faction's folder may be both given away and written over
        for rel, raw in p.writes + [(rel, src.read_bytes()) for rel, src in p.copies]:
            w.write(rel, raw)
            file_op("WRITE", Path(mod.data) / rel, f"{len(raw)} bytes")
        for rel in p.drops:
            w.drop(rel)
            file_op("DELETE", Path(mod.data) / rel)
    except BaseException:
        transfer._put_back(w.data, w.root, w.manifest)
        raise
    names = ", ".join(r["faction"] for r in p.rows)
    summary = _i18n.msg("eng.settlefaction.summary", "battle settlements of {factions} in {mod}", factions=names, mod=mod.name)
    config.append_log({
        "id": tid, "when": time.strftime("%Y-%m-%d %H:%M:%S"), "mode": "minor", "action": "battle_settlements",
        "source": mod.name, "source_root": str(mod.root), "dest": mod.name, "dest_root": str(mod.root),
        "unit_type": names, "resolved_type": "", "options": {}, "applied": True, "undone": False, "note": "",
        "summary": summary, "warnings": p.warnings, "manifest": w.manifest, "backup_root": str(w.root)})
    log.info("BATTLE SETTLEMENTS %s: %s, %d file(s), %d texture(s) and model(s), %d taken away, %d other faction(s) pinned, id=%s",
             mod.name, names, len(p.writes), len(p.copies), len(p.drops), len(p.kept), tid)
    return dict(p.payload(), ok=True, id=tid, summary=summary)
