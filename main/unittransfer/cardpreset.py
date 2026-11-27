"""Phase 129: the card maker's presets, and which units a run of them makes.

A preset is the card's settings a unit does not own (size, pose, camera,
lights, ground, finish, gear, framing), kept for one or more skeletons (none:
any) and, if wanted, a culture or a faction. A skeleton may have several; a
run takes the first saved, or one at random when asked. They live in ``config/armory/card_presets.json``.

A unit's skeleton is its soldier line's first modeldb row's primary skeleton,
the one the game plays it on (``armunit._skeleton``)."""
import json
import random
from collections import Counter
from typing import Iterable, List, Optional

from . import armory
from . import i18n as _i18n

# what a unit owns, never kept in a preset: its parts, copies, texture, crew,
# and the card maker's own working notes
UNIT_KEYS = {"unit", "name", "off", "pick", "oxf", "gxf", "dups", "texFaction", "crouch", "mountAct",
             "saved", "give", "err", "poseNote", "poseNote2", "preset", "animAct"}
MAX_BYTES = 4_000_000


class PresetError(ValueError):
    pass


def _file():
    return armory.ARMORY_DIR / "card_presets.json"


def _write(presets: list) -> list:
    _file().parent.mkdir(parents=True, exist_ok=True)
    _file().write_text(json.dumps(presets, indent=1), encoding="utf-8")
    return presets


def load() -> list:
    try:
        data = json.loads(_file().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    out = [p for p in data if isinstance(p, dict) and isinstance(p.get("name"), str) and isinstance(p.get("c"), dict)]
    for p in out:
        # before 2026-11-27's second round a preset had one skeleton
        if not isinstance(p.get("skeletons"), list):
            p["skeletons"] = [p["skeleton"]] if p.get("skeleton") else []
        p.pop("skeleton", None)
    return out


def _skels(preset: dict) -> List[str]:
    got = preset.get("skeletons")
    if not isinstance(got, list):
        got = [preset.get("skeleton")]
    return sorted({_key(x) for x in got if _key(x)})


def _key(v) -> str:
    return str(v or "").strip().lower()[:120]


def save(preset: dict) -> list:
    """Keeps a preset under its name, replacing one of the same name."""
    if not isinstance(preset, dict):
        raise PresetError(_i18n.msg("eng.cardpreset.not_a_preset", "not a preset"))
    name = str(preset.get("name") or "").strip()[:80]
    c = preset.get("c")
    if not name:
        raise PresetError(_i18n.msg("eng.cardpreset.no_name", "give the preset a name"))
    if not isinstance(c, dict):
        raise PresetError(_i18n.msg("eng.cardpreset.no_settings", "the preset has no settings"))
    keep = {k: v for k, v in c.items() if isinstance(k, str) and k not in UNIT_KEYS}
    rec = {"name": name, "skeletons": _skels(preset), "culture": _key(preset.get("culture")),
           "faction": _key(preset.get("faction")), "c": keep}
    act = preset.get("act")
    if isinstance(act, dict) and isinstance(act.get("action"), str):
        rec["act"] = {"action": act["action"][:120], "t": max(0.0, min(1.0, float(act.get("t") or 0)))}
    if len(json.dumps(rec)) > MAX_BYTES:
        raise PresetError(_i18n.msg("eng.cardpreset.too_big", "the preset is too big (its ground picture?)"))
    return _write([p for p in load() if p["name"] != name] + [rec])


def delete(name: str) -> list:
    return _write([p for p in load() if p["name"] != name])


def fitting(presets: Iterable[dict], skeleton: str, factions: Iterable[str] = (),
            cultures: Iterable[str] = ()) -> List[dict]:
    """The presets that fit a unit best, in the order saved: of those whose
    skeletons, faction and culture each match or are "any", the ones naming
    skeletons win, then a faction, then a culture."""
    skeleton = _key(skeleton)
    facs, cults = {_key(f) for f in factions}, {_key(c) for c in cultures}
    found, score = [], None
    for p in presets:
        sk, fac, cul = _skels(p), p.get("faction") or "", p.get("culture") or ""
        if (sk and skeleton not in sk) or (fac and fac not in facs) or (cul and cul not in cults):
            continue
        s = (bool(sk), bool(fac), bool(cul))
        if score is None or s > score:
            found, score = [p], s
        elif s == score:
            found.append(p)
    return found


def best(presets: Iterable[dict], skeleton: str, factions: Iterable[str] = (),
         cultures: Iterable[str] = ()) -> Optional[dict]:
    """The first saved of the presets that fit a unit best (``fitting``)."""
    got = fitting(presets, skeleton, factions, cultures)
    return got[0] if got else None


def unit_skeleton(mod, unit) -> str:
    from . import armunit
    return armunit._skeleton(mod, unit.soldier_model)[0]


def unit_cultures(mod, factions: Iterable[str]) -> List[str]:
    fc = {k.lower(): v for k, v in (mod.faction_cultures or {}).items()}
    return sorted({fc[f.lower()] for f in factions if f.lower() in fc})


def skeletons(mod) -> List[dict]:
    """The mod's skeletons, most units first: each with how many units play
    it and one of them."""
    count, example = Counter(), {}
    for u in mod.edu.units:
        sk = unit_skeleton(mod, u)
        if sk:
            count[sk] += 1
            example.setdefault(sk, u.type)
    return [{"skeleton": sk, "units": n, "example": example[sk]}
            for sk, n in sorted(count.items(), key=lambda kv: (-kv[1], kv[0]))]


def plan(mod, presets: list, target: dict, preset: str = "", same_skeleton: bool = True,
         skip: Iterable[str] = (), shuffle: bool = False, rng: Optional[random.Random] = None) -> List[dict]:
    """The units a run makes cards for, in EDU order, each with its skeleton,
    the faction it is made for and its preset; ``why`` says why one is left
    out: ``session`` (it has a card session and ``skip`` names it),
    ``choices`` the presets that fit it as well (one of them taken at random
    with ``shuffle``, else the first),
    ``skeleton`` (the named preset is for another skeleton) or ``none`` (no
    preset fits it)."""
    target = target or {}
    kind, value = target.get("kind") or "all", _key(target.get("value"))
    picked = {str(t) for t in target.get("units") or []}
    fc = {k.lower(): v.lower() for k, v in (mod.faction_cultures or {}).items()}
    skip = set(skip or ())
    named = next((p for p in presets if p["name"] == preset), None) if preset else None
    if preset and named is None:
        raise PresetError(_i18n.msg("eng.cardpreset.no_such_preset", "no preset named {name}", name=preset))
    rows = []
    for u in mod.edu.units:
        owners = [f.lower() for f in u.ownership]
        if kind == "faction":
            if value not in owners:
                continue
            facs = [value]
        elif kind == "culture":
            facs = [f for f in owners if fc.get(f) == value]
            if not facs:
                continue
        elif kind == "units":
            if u.type not in picked:
                continue
            facs = owners
        else:
            facs = owners
        sk = unit_skeleton(mod, u)
        cults = sorted({fc[f] for f in facs if f in fc})
        ties = [named] if named is not None else fitting(presets, sk, facs, cults)
        p = (rng or random).choice(ties) if shuffle and len(ties) > 1 else (ties[0] if ties else None)
        why = ""
        if u.type in skip:
            why = "session"
        elif named is not None and same_skeleton and _skels(named) and sk not in _skels(named):
            why = "skeleton"
        elif p is None:
            why = "none"
        mine = [f for f in facs if f not in ("slave", "merc", "mercs")] or facs
        rows.append({"type": u.type, "skeleton": sk, "faction": mine[0] if mine else "",
                     "preset": p["name"] if p is not None and not why else "", "why": why,
                     "choices": [t["name"] for t in ties] if not why else []})
    return rows


def saved_card(name: str, kind: str = "card", ext: str = ".png"):
    """The PNG ``armory.save_card`` wrote for a card or an info card (with
    ``ext=".tga"`` the TGA beside it, the one the game reads), or None."""
    import re
    safe = re.sub(r"[^A-Za-z0-9_\-]", "_", (name or "").strip())
    if not safe:
        return None
    stem = f"{safe}_info" if kind == "info" else f"#{safe}"
    f = armory.ARMORY_DIR / "cards" / safe / f"{stem}{ext if ext in ('.png', '.tga') else '.png'}"
    return f if f.is_file() else None
