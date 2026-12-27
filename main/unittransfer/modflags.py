"""Per-mod flags: whether the mod runs on **M2TWEOP**, on **M2EX**, or on both.

The M2TWEOP one says which way a thing is done where the two differ (the testudo).
It is not :mod:`unittransfer.eop`, which is about where a mod's extra unit files
live. The M2EX one does more. M2EX replaces the engine's own hardcoded
tables, so the ceilings the vanilla executable has simply are not there: the
31-faction cap, the 500-unit cap, the caps on a trait's levels and an ancillary's
effects, the 32 recruitment slots a building may offer. A mod built for it sits
over several of them by design.

Reporting the caps anyway turned every check on such a mod into a page of
findings that were all deliberate. Both flags are **found** by what lies in the
mod's folder and the game's (:func:`found`), and a tick set by hand on the Home
screen or in Settings stands against that: a mod can run on M2EX and show no sign
of it. From then on:

  * the cap findings are dropped rather than shown (:func:`uncapped`), and
  * the 500-unit transfer warning is suppressed, the same way ticking it off on
    the warning itself already did, and
  * the map is **read** past the engine's two map ceilings - 510 tiles a side
    and 200 colours in ``map_regions.tga``. Those two are not findings that can
    be dropped after the fact: over either of them the index does not build, and
    a map screen with no region table says "no region" on every tile of a map
    that plays. :attr:`unittransfer.campmap.CampaignMap.uncapped` is where the
    map half of the toolkit asks this question, and it is the same flag.

Nothing else changes. A cap finding is *only* the "you are over the engine's
number" one - every other check on the same record (a missing text key, a
line in the wrong order, a name nothing defines) still runs, because none of
those are things M2EX makes legal.

What is set by hand is stored the way the EOP folders are: a table in
``config/settings.json`` keyed by the mod's resolved root path, so it survives the
mod being renamed in the picker and cannot be confused with another mod of the same
name somewhere else. What is only found is not stored.
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Dict, Iterable, List, Tuple

from . import config
from .eop import EOP_DIR_NAMES

#: The finding kinds that are engine ceilings, and nothing else. Each one is a
#: count against a number baked into the vanilla executable - the number M2EX
#: replaces - so these are exactly the findings that stop being true on a mod
#: that runs on it.
CAP_FINDINGS = frozenset({
    "too-many-factions",        # descr_sm_factions.txt: vanilla loads 31
    "too-many-levels",          # one trait: 9 levels
    "too-many-antitraits",      # one trait: 20 antitraits
    "too-many-excluded",        # one ancillary: 3 ExcludedAncillaries
    "too-many-effects",         # one ancillary: 8 Effect lines
    "recruit-limit",            # one building: 32 recruitment slots
    "recruit-limit-always",
    "too-many-units",           # export_descr_unit.txt: 500 units (39)
})

#: the flags, each the settings.json key of its table: root -> set on or off by hand
FLAGS = ("eop", "m2ex")

#: M2TWEOP's own files, which it puts in the mod folder
_EOP_FILES = ("m2tweop_gui.exe", "m2tweoplibrary.dll")
#: files in ``data/`` that only M2EX reads; the original game has none so named
_EX_FILE = re.compile(r"descr_(\w+_)?ex\.(txt|xml)$", re.I)
_EX_START = re.compile(r"m2ex\w*\.exe\b", re.I)
_ORIGINALS = ("medieval2.exe", "kingdoms.exe")


def _root_of(mod) -> "Path | str":
    """The mod folder, whether the caller had a :class:`~unittransfer.mod.Mod` or a
    plain path.

    ``getattr(mod, "root", mod)`` is what this used to be, and on a ``Path`` it is
    a trap: ``Path.root`` is the path's own ANCHOR - ``'\'`` on Windows - not a
    folder anyone means. Every mod handed in as a path therefore keyed to the
    drive root of the process's working directory instead of itself, so
    ``/api/mods`` (which reads the flag straight off the discovered path) reported
    every mod's mark as whatever one shared bogus row said. Ticking a mod on the
    Home card still looked right - that response is answered from a ``Mod``, which
    has a real ``.root`` - and the tick then vanished the next time the mod list
    was fetched.
    """
    if isinstance(mod, (str, Path)):
        return mod
    # 96e2: a rehearsal copy of a mod answers for the mod it was made from
    return getattr(mod, "flag_root", None) or getattr(mod, "root", None) or mod


def _key(root) -> str:
    """The settings-table key for a mod root - resolved, slashed and folded.

    The same normalisation :func:`unittransfer.eop._key` uses, and for the same
    reason: the browser hands back a path with whatever separators and casing the
    OS dialog produced, and two spellings of one folder must not become two rows.
    """
    p = Path(root)
    try:
        return str(p.resolve()).replace("\\", "/").casefold()
    except OSError:
        return str(p).replace("\\", "/").casefold()


def names_in(folder: Path) -> Dict[str, str]:
    """What a folder holds, by lower-cased name; nothing when it is not there."""
    try:
        return {p.name.lower(): p.name for p in folder.iterdir()}
    except OSError:
        return {}


def starts_m2ex(folder: Path, names: Dict[str, str], mod: str = "") -> Tuple[str, str]:
    """The first ``.bat`` here that starts M2EX (with ``mods/<mod>``) and the program it starts, or two ""."""
    for low, name in sorted(names.items()):
        if low.endswith(".bat"):
            try:
                text = (folder / name).read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            if _EX_START.search(text) and (not mod or re.search(rf"mods[\\/]{re.escape(mod)}(?![\w-])", text, re.I)):
                return name, _EX_START.search(text).group(0)
    return "", ""


#: root -> (when its three folders last changed, what was found)
_FOUND: Dict[str, tuple] = {}


def found(mod) -> Dict[str, str]:
    """What the mod runs on by what lies in its folder and the game's: the file
    that says so for each of :data:`FLAGS`, or "". Looked at again only when one
    of the folders has changed, as every check on a mod asks this."""
    root = Path(_root_of(mod))
    data, game = root / "data", root.parent.parent
    stamp = []
    for folder in (root, data, game):
        try:
            stamp.append(folder.stat().st_mtime_ns)
        except OSError:
            stamp.append(0)
    was = _FOUND.get(str(root))
    if was and was[0] == stamp:
        return was[1]
    out = {f: "" for f in FLAGS}
    if stamp[0]:
        mine, beside = names_in(root), names_in(game)
        out["eop"] = next((mine[n] for n in _EOP_FILES + EOP_DIR_NAMES if n in mine), "")
        out["m2ex"] = next((n for low, n in sorted(names_in(data).items()) if _EX_FILE.match(low)), "") \
            or starts_m2ex(root, mine)[0] or starts_m2ex(game, beside, root.name)[0]
        if not out["m2ex"] and not any(n in beside for n in _ORIGINALS):
            out["m2ex"] = next((n for low, n in sorted(beside.items()) if _EX_START.fullmatch(low)), "")
    _FOUND[str(root)] = (stamp, out)
    return out


def _is(mod, flag: str) -> bool:
    hand = (config.load_settings().get(flag) or {}).get(_key(_root_of(mod)))
    return bool(found(mod)[flag]) if hand is None else bool(hand)


def _set(mod, flag: str, on: bool) -> bool:
    table, key = dict(config.load_settings().get(flag) or {}), _key(_root_of(mod))
    if bool(on) == bool(found(mod)[flag]):
        table.pop(key, None)
    else:
        table[key] = bool(on)
    config.save_settings(**{flag: table})
    return bool(on)


def is_eop(mod) -> bool:
    """Does this mod run on M2TWEOP? What was set by hand, else what is found."""
    return _is(mod, "eop")


def is_m2ex(mod) -> bool:
    """Does this mod run on M2EX? What was set by hand, else what is found."""
    return _is(mod, "m2ex")


def set_eop(mod, on: bool) -> bool:
    return _set(mod, "eop", on)


def set_m2ex(mod, on: bool) -> bool:
    """Mark (or unmark) this mod. Returns what it is now."""
    return _set(mod, "m2ex", on)


def copy_marks(mod, new) -> None:
    """A mod made from ``mod`` runs on what that one runs on."""
    for flag in FLAGS:
        _set(new, flag, _is(mod, flag))


def uncapped(findings: Iterable[Dict], mod) -> List[Dict]:
    """``findings`` with the engine-ceiling ones dropped when ``mod`` is M2EX.

    Called where a module hands its findings out with the mod in hand - its
    overview, its detail pane and its plan - rather than inside the ``check``
    functions themselves, which are pure and take a parsed file rather than a
    mod. One seam, one list of kinds, and every editor gets the same answer.
    """
    rows = list(findings)
    if not rows or not getattr(mod, "m2ex", False):
        return rows
    return [f for f in rows if f.get("kind") not in CAP_FINDINGS]
