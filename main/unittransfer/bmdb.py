"""Mod-wide battle_models.modeldb tools - the third mode of the app.

:mod:`unittransfer.edit` edits the modeldb entries *one unit* points at. This
module works on the file as a whole:

  * **browse / edit every entry**, not just a unit's - the payload it hands the
    UI is exactly the one the unit editor's model card renders
    (:func:`unittransfer.edit.model_payload`), and edits are planned by
    :func:`unittransfer.edit.plan_bmdb`, so both modes share one engine;
  * **audit** the file: which entries nothing references any more, which entries
    exist only because a unit's ``soldier`` line names them (and could be pointed
    at an existing twin instead), and which files under ``data/unit_models`` no
    entry mentions at all;
  * **clean up**: drop those entries from the mod's modeldb and *move* their
    files out into a folder of the user's choosing, mirroring the mod's own
    layout so the whole thing can be dropped back in later. That folder also gets
    a standalone modeldb holding only the removed entries;
  * **drop dead mounts**: a ``descr_mount.txt`` definition no unit rides is a
    modeldb entry held alive by nothing, so removing the mount is usually what
    makes its model removable. Opt-in, and the removed blocks are exported too.

Why it matters: M2TW loads the entire modeldb into memory and big overhauls sit
near the engine's limits, so entries and meshes that nothing references cost real
budget. Nothing is deleted outright - everything moves to the export folder and
every touched file is backed up, so 🕑 Log → Undo restores the mod exactly.

What counts as "referenced":
  * ``export_descr_unit.txt`` - ``soldier`` / ``officer`` / ``armour_ug_models``
  * ``descr_mount.txt`` - a mount's model
  * ``descr_character.txt`` - ``battle_model`` (generals, agents)
  * every campaign and battle script in the mod - ``descr_strat.txt``,
    ``campaign_script.txt`` and ``descr_battle.txt``, wherever they live:
    ``battle_model`` again, but written inline in a comma-separated character
    line rather than on its own, so those get a looser pattern - *and*
    ``change_battle_model <faction> <who> <model>``, the script command that
    swaps a character's model mid-campaign and puts the model last. See
    :func:`script_models`. The whole mod
    root is walked for them rather than the campaign folder, because a custom
    campaign sits a folder deeper, a custom battle sits on another tree entirely,
    and an installer's ``Activate/`` or ``extra/`` copy becomes the live mod the
    moment somebody runs the mod's own switcher. See :func:`campaign_files`.
  * **every ``.lua`` script in the mod** - M2TWEOP mods create units, swap models
    and spawn characters from Lua, and none of that is written down in any
    ``.txt``. Any entry name a script mentions is off limits; see
    :mod:`unittransfer.luascan`.
  * anything else: any ``data/descr_*.txt`` that merely *mentions* the name is
    treated as a reference too, bar the two in :data:`DESCR_SKIP` that cannot
    name a battle model at all. That is deliberately over-cautious - a false
    "still used" costs nothing, a false "unused" silently breaks a mod.

And when the nets were not wide enough - which is a thing that is only ever
discovered afterwards, with the mod already crashing - :func:`recheck` reads the
cleanup log back, re-tests everything past runs removed against the nets above as
they stand *today*, and reports what should not have gone and whether a copy of it
still exists to put back. :func:`revert_recheck` does the putting back.
"""
from __future__ import annotations

import logging
import os
import re
import shutil
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Dict, List, Optional, Sequence, Tuple, Union

from . import config, edit, eop, luascan, modeldb
from . import edu as edu_mod
from . import mounts as mounts_mod
from .logutil import block, caught, counted, file_op, fingerprint, log
from .mod import Mod
from . import i18n as _i18n
from . import modeltext

# Slot kinds an entry can be referenced from. "soldier" is called out separately
# because it is the one the merge suggestions are about; OTHER_KINDS is "doing a
# real job somewhere a soldier merge cannot follow", which is every other kind -
# spelling it out that way means a new kind is covered everywhere by adding it here.
SLOT_KINDS = ("soldier", "officer", "armour", "mount", "character", "campaign")
OTHER_KINDS = tuple(k for k in SLOT_KINDS if k != "soldier")

# Name of the standalone modeldb written into the export folder. Deliberately NOT
# battle_models.modeldb: the export mirrors the mod's data/ tree so it can be
# copied back, and a file with that name would overwrite the real one.
EXPORT_DB_NAME = "removed_battle_models.modeldb"
EXPORT_MOUNTS_NAME = "removed_mounts.txt"   # the descr_mount.txt blocks, verbatim
UNUSED_SUBDIR = "unused_files"          # files no entry mentions at all
README_NAME = "README.txt"

# The campaign files that can name a battle model, relative to each campaign folder.
CAMPAIGN_FILES = ("descr_strat.txt", "campaign_script.txt")

# data/descr_*.txt files the over-cautious "somebody still mentions it" net skips.
# Everything else in that glob counts, so a file only belongs here when it CANNOT
# name a battle model or a mount - otherwise a false "unused" breaks a mod.
DESCR_SKIP = {
    # Where mounts are *defined*, not used: the only battle model a mount block
    # names is its `model` line, which `entry_users` already counts as a real
    # "mount" reference. Including it would make every mount's model look
    # "mentioned somewhere else" and the dead-mount pass could never free one.
    "descr_mount.txt",
    # Strat-map models only: its `model_flexi` / `texture` lines point at
    # data/models_strat, never at a unit_models battle model - so a name matching
    # in here is a coincidence, and one that pins a genuinely dead entry in place.
    "descr_model_strat.txt",
}

_TOKEN_RE = re.compile(r"[a-z0-9_.\-]+")
_COMMENT_RE = re.compile(r";[^\n]*")
# descr_character.txt puts `battle_model` on a line of its own...
_BATTLE_MODEL_RE = re.compile(r"^\s*battle_model\s+(\S+)", re.IGNORECASE | re.MULTILINE)
# ...but descr_strat.txt and campaign_script.txt write it inline, in the middle of
# a comma-separated character line ("character x, general, battle_model foo, ..."),
# so there it needs a comma to count as both a separator and a terminator.
#
# ...and a campaign script has a THIRD form: `change_battle_model` is a script
# command that swaps a character's model mid-campaign, and it puts the model LAST
#
#     change_battle_model turks leader aragorn_arnor
#
# which breaks both patterns above at once. The bare-word one never fires,
# because the character before `battle_model` is `_` rather than a space or a
# comma; and if it were loosened to fire, it would capture `turks` - the faction,
# not the model. An entry named only this way is invisible to every other net in
# this module (no unit fields it, no mount or descr_character.txt names it), so
# it looks like textbook dead weight and the cleanup deletes the model a mod
# swaps its faction leader to at the climax of its own campaign.
#
# So the keyword is matched with whatever prefix it carries, and where the model
# sits is decided from that prefix: `battle_model` is followed by its model,
# anything_else_battle_model is a command whose LAST argument is the model. That
# also covers a variant nobody has written yet - an unknown `*_battle_model`
# command is read as a command rather than silently ignored.
_BATTLE_MODEL_KEYWORD_RE = re.compile(r"(?:^|[\s,])([a-z_]*battle_model)[\s,]+([^\n;]+)",
                                      re.IGNORECASE | re.MULTILINE)
_BATTLE_MODEL_INLINE_RE = re.compile(r"(?:^|[\s,])battle_model[\s,]+([^\s,]+)",
                                     re.IGNORECASE | re.MULTILINE)


# A scan / cleanup of a big mod is one multi-second call, so both take an optional
# ``(percent, label)`` sink the server exposes to the page - the bar then shows
# where the job really is instead of sitting at a made-up width.
Progress = Optional[Callable[[int, str], None]]


def _reporter(progress: Progress) -> Callable[[float, str], None]:
    """Wrap an optional sink so the callers below can report unconditionally.

    Reporting is never allowed to break the job it is describing, so a sink that
    raises (a poller's dict gone, anything) is swallowed.
    """
    def report(pct: float, label: str) -> None:
        if progress is None:
            return
        try:
            progress(max(0, min(100, int(pct))), label)
        except Exception:
            pass
    return report


# ---------------------------------------------------------------------------
# who references what


def _read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="latin-1")
    except OSError:
        return ""


def entry_users(mod: Mod) -> Dict[str, Dict[str, List[str]]]:
    """``entry name -> {slot kind: [referrers]}`` across every file that names one.

    A referrer is a unit type, a ``mount:<name>`` or a ``character:<type>`` - the
    thing the UI shows so "unused" can be checked by eye before anything moves.
    """
    users: Dict[str, Dict[str, List[str]]] = {}

    def add(name: str, kind: str, who: str) -> None:
        if not name:
            return
        slot = users.setdefault(name.lower(), {k: [] for k in SLOT_KINDS})
        if who not in slot[kind]:
            slot[kind].append(who)

    for u in mod.edu.units:
        # a mixed unit has no soldier line to point somewhere else, so its
        # skeleton model is held like the rest of its block
        add(u.soldier_model, "armour" if u.soldier_tiers else "soldier", u.type)
        for o in u.officers:
            add(o, "officer", u.type)
        for a in u.upgrade_models:
            add(a, "armour", u.type)
        add(getattr(u, "dismount_model", ""), "armour", u.type)
    for mount_name, model in mod.mount_uses:
        add(model, "mount", f"mount:{mount_name}")
    for name in _character_models(mod):
        add(name, "character", "file:descr_character.txt")
    for name, where in _campaign_models(mod):
        add(name, "campaign", f"file:{where}")
    return users


def describe_users(users: Dict[str, Dict[str, List[str]]], name: str) -> str:
    """``"the soldier model for Gondor Infantry, …"``, or ``""`` if nothing names it.

    Phrased for a warning line, so the slot is named as well as the referrer: the
    whole point of the message is that the entry is not the dead weight the list
    it came from said it was. :mod:`unittransfer.dupes` shows the same sentence
    for a duplicated name, which is why this one is not private.
    """
    slots = users.get(name)
    if not slots:
        return ""
    parts = []
    for kind in SLOT_KINDS:
        who = [short_referrer(w) for w in slots[kind]]
        if not who:
            continue
        shown = ", ".join(who[:3])
        if len(who) > 3:
            shown += f" and {len(who) - 3} more"
        parts.append(f"the {kind} model for {shown}")
    return "; ".join(parts)


def _kept_by_mention(name: str, row: dict, merge: bool = False) -> str:
    """The warning line for an entry a file or a script names by string.

    Worth spelling out rather than saying "still used": the reference is not in
    any unit's block, so the user looking at the mod would not find it - the point
    of the message is to name the file they should open.
    """
    what = "merge skipped" if merge else "kept"
    if row.get("lua"):
        why = ("a Lua script names it" if not row.get("in_comment")
               else "a Lua script names it (in a comment - left protected on purpose)")
        return (f"'{name}' - {what}: {why}, at {row['file']}. M2TWEOP scripts refer to "
                "battle models by name, so removing the entry would break that script "
                "the first time it runs.")
    return (f"'{name}' - {what}: {row['file']} names it. Nothing in the EDU points at "
            "it, but that file does, so it is left alone.")


def short_referrer(who: str) -> str:
    """``"mount:x"`` / ``"file:y"`` -> ``"x"`` / ``"y"``; a unit type is unchanged."""
    return who.split(":", 1)[1] if who.startswith(("mount:", "file:")) else who


def _character_models(mod: Mod) -> List[str]:
    """``battle_model`` names from descr_character.txt (generals and agents)."""
    path = mod.data / "descr_character.txt"
    if not path.is_file():
        return []
    return [m.group(1).lower() for m in _BATTLE_MODEL_RE.finditer(_read_text(path))]


def campaign_files(mod: Mod) -> List[Path]:
    """Every campaign / battle script in the mod, wherever it lives.

    The whole mod root is walked (:func:`unittransfer.luascan.mod_files`) rather
    than the campaign folder, because a mod puts these files in more places than
    one, and every place it puts them is a place the cleanup can be wrong about:

      * ``data/world/maps/campaign/<name>/`` - all of them, not just
        ``imperial_campaign``: overhauls rename it, and a model kept alive only by
        an alternate campaign must not be reported as dead;
      * one folder *deeper* than that - ``campaign/custom/<name>/`` is how custom
        campaigns are shipped, and a walk of the campaign folder's immediate
        children misses every one of them;
      * ``data/world/maps/battle/custom/<name>/descr_battle.txt`` - a custom
        battle names its characters' battle models the same inline way a
        ``descr_strat.txt`` does, on a tree the cleanup never used to open;
      * an installer's alternate trees (``Activate/``, ``extra/`` and friends).
        Those are copies *now* and the live mod the moment somebody runs the
        mod's own switcher, so a model only they name is not dead weight - it is
        the model the next configuration needs;
      * ``eopData/`` beside ``data/``. M2TWEOP keeps its own
        ``campaign_script.txt`` there and that copy is the one such a mod really
        edits. It is usually a near-duplicate of the one under ``data/``, but
        "usually" is not a safety net: a character added only to the EOP copy
        names a battle model that exists nowhere else.

    Same reasoning as :mod:`unittransfer.luascan` walking the whole mod root: a
    false "still used" costs nothing, a false "unused" silently breaks a mod.
    """
    out: List[Path] = list(mod.scanned_files["campaign"])
    seen = {p.resolve() for p in out}
    for eop_dir in mod.eop_dirs:                # may sit outside the mod root
        for name in CAMPAIGN_FILES:
            path = eop_dir / name
            if path.is_file() and path.resolve() not in seen:
                out.append(path)
                seen.add(path.resolve())
    return out


def campaign_label(mod: Mod, path: Path) -> str:
    """How a campaign file is named in the UI - its path inside the mod.

    ``<folder>/<file>`` was enough while only the campaign folder was read; now
    that the same two filenames turn up in half a dozen trees, the parent folder
    alone no longer says which file is meant.
    """
    try:
        return path.relative_to(mod.root).as_posix()
    except ValueError:
        return f"{path.parent.name}/{path.name}"


# The other battle_models.modeldb files a mod carries - `battle_models.modeldb.bak`,
# `battle_models_og.modeldb`, a copy some other tool wrote under `from_modeldb/` -
# are deliberately NOT read, by anything here. They look like a second opinion
# about which meshes are alive and they are not one: every one of them is a
# snapshot of an OLDER state of the same file, so honouring them would hold alive
# every file the mod has ever used at any point in its history and no cleanup
# could free anything again. The live `data/unit_models/battle_models.modeldb` is
# the only database the game loads and the only one this module believes.


def script_models(text: str) -> List[str]:
    """Every model a campaign / battle script's ``*battle_model`` keywords name.

    Both forms, in one pass - see :data:`_BATTLE_MODEL_KEYWORD_RE` for why there
    are two:

      * ``battle_model <model>`` - inline in a comma-separated character line, so
        the model is the first argument and a comma ends it;
      * ``change_battle_model <faction> <who> <model>`` - a script command, where
        the model is the argument on the *end*. Taking the last one rather than
        the third also keeps a two-argument variant working, which matters
        because this is the form nothing was reading at all.
    """
    out: List[str] = []
    for m in _BATTLE_MODEL_KEYWORD_RE.finditer(text):
        keyword, rest = m.group(1).lower(), m.group(2)
        if keyword == "battle_model":
            name = rest.split(",")[0].split()[0] if rest.split() else ""
        else:
            args = rest.split()
            name = args[-1] if args else ""
        name = name.strip().strip(",").lower()
        if name:
            out.append(name)
    return out


#: a campaign file -> (its size and time, the models it names)
_SCRIPT_MODELS: Dict[str, Tuple[tuple, List[str]]] = {}


def _models_named_in(path: Path) -> List[str]:
    """:func:`script_models` of a file, its comments left out. Kept until the file
    changes: a mature mod's scripts run to megabytes, and the model list, the audit
    and the cleanup each read all of them."""
    try:
        st = path.stat()
    except OSError:
        return []
    at = (st.st_size, st.st_mtime_ns)
    hit = _SCRIPT_MODELS.get(str(path))
    if hit is None or hit[0] != at:
        hit = _SCRIPT_MODELS[str(path)] = (at, script_models(_COMMENT_RE.sub("", _read_text(path))))
    return hit[1]


def _campaign_models(mod: Mod) -> List[Tuple[str, str]]:
    """``(model name, "<path in the mod>")`` for every model a script names.

    These name the model a *specific* character on the campaign map fights with -
    nothing in the EDU or descr_mount points at them, so without this pass they
    look completely unreferenced and the cleanup would happily delete them.
    Comments are stripped first: campaign_script.txt is mostly commented-out
    history in a mature mod, and a commented reference is not a reference.
    """
    out: List[Tuple[str, str]] = []
    for path in campaign_files(mod):
        label = campaign_label(mod, path)
        out += [(name, label) for name in _models_named_in(path)]
    return out


def ridden_mounts(mod: Mod) -> set:
    """Lowercased mount names some unit's EDU ``mount`` line names."""
    return {u.mount.lower() for u in mod.edu.units if u.mount}


def _mount_mentions(mod: Mod,
                    report: Optional[Callable[[float, str], None]] = None) -> Dict[str, str]:
    """``mount name -> the file that mentions it``, for mounts.

    The same over-cautious net the entries get, but by whole name rather than by
    token: mount names contain spaces ("gondor horse"), so they cannot be looked
    up in :func:`_descr_tokens`. :data:`DESCR_SKIP` is left out for the reasons
    given there. The mod's Lua scripts are searched the same way - a mount a
    script hands to the engine is as ridden as one an EDU line names.

    Every name goes into ONE alternation so each file is scanned once. A regex per
    name per file is a hundred-odd passes over the same megabytes, and on a big
    mod that alone was most of the audit's running time.
    """
    names = [m.type for m in mod.mount_file.mounts if m.type]
    if not names:
        return {}

    # Whitespace in the name may be a tab in the file, and a name must not match as
    # a fragment of a longer one ("horse" inside "war horse"). `/ \ . -` are in the
    # boundary class as well so a name never matches a path segment - a mount called
    # "camel" is not a reference just because descr_skeleton.txt loads
    # animations/camel/Camel_Idle.CAS.
    def body(name: str) -> str:
        return r"\s+".join(re.escape(p) for p in name.lower().split())

    by_key = {" ".join(n.lower().split()): n for n in names}
    # longest alternative first, so at one position "war horse" beats "horse"
    alts = sorted((body(n) for n in names), key=len, reverse=True)
    rx = re.compile(r"(?<![a-z0-9_./\\-])(?:" + "|".join(alts) + r")(?![a-z0-9_./\\-])")

    paths = [p for p in sorted(mod.data.glob("descr_*.txt"))
             if p.name.lower() not in DESCR_SKIP]
    out: Dict[str, str] = {}
    for i, path in enumerate(paths):
        if report:
            report(i / (len(paths) or 1), path.name)
        text = _read_text(path).lower()
        if not text:
            continue
        for m in rx.finditer(text):
            name = by_key.get(" ".join(m.group(0).split()))
            if name is not None:
                out.setdefault(name, path.name)   # the first file that names it
    for name, hit in luascan.phrase_scan(mod, names).items():
        out.setdefault(name, hit.label())
    if report:
        report(1.0, "")
    return out


def mount_audit(mod: Mod, users: Dict[str, Dict[str, List[str]]],
                mentions: Dict[str, dict],
                report: Optional[Callable[[float, str], None]] = None
                ) -> Tuple[List[dict], List[dict]]:
    """``(mounts no unit rides, mounts held back because a descr_*.txt names one)``.

    ``frees_model`` on a row is the interesting part: it means removing that mount
    is the *only* thing keeping its modeldb entry alive, so ticking the mount lets
    the entry go with it. It is false when some other slot still names the model,
    when a second mount also names it and that one is staying, or when the entry is
    protected for any of the usual reasons.

    TWO mention maps meet here and they are not interchangeable. ``mentions`` is
    the caller's, keyed by modeldb ENTRY name with a row per name; ``by_mount`` is
    this function's own, keyed by MOUNT name with a bare filename. Every lookup
    below therefore has to pick the one that matches its key: a mount name goes to
    ``by_mount``, a model name to ``mentions``. They used to share the name
    ``mentions``, the second assignment shadowing the parameter, and the two
    model-keyed lookups silently read the mount map - which answers for the wrong
    thing whenever a mount and an entry share a name (four of them in DaC) and
    hands :func:`mention_file` a string where it wants a row.
    """
    if not mod.mount_file.mounts:
        return [], []
    ridden = ridden_mounts(mod)
    by_mount = _mount_mentions(mod, report)
    entries = mod.modeldb.by_name()

    dead = [m for m in mod.mount_file.mounts
            if m.type and m.type.lower() not in ridden and m.type not in by_mount]
    dead_low = {m.type.lower() for m in dead}

    rows: List[dict] = []
    for m in dead:
        model = (m.model or "").lower()
        slots = users.get(model) or {}
        others = [short_referrer(w) for k in SLOT_KINDS if k != "mount"
                  for w in slots.get(k, [])]
        # a model two mounts share only comes free when BOTH of them go
        other_mounts = [short_referrer(w) for w in slots.get("mount", [])
                        if short_referrer(w).lower() not in dead_low]
        entry = entries.get(model)
        # `mentions`, not `by_mount`: the question is whether anything still names
        # this MODEL, which is what would keep the entry alive after the mount goes
        frees = bool(model) and entry is not None and not others and not other_mounts \
            and not entry.first_entry_pad and model not in mentions
        rows.append({
            "mount": m.type,
            "class": m.mount_class,
            "model": m.model,
            "in_db": entry is not None,
            "frees_model": frees,
            "kept_by": (others + other_mounts)[:4],
            "mentioned_in": mention_file(mentions, model) if entry is not None else "",
        })
    rows.sort(key=lambda r: r["mount"].lower())
    held = [{"mount": name, "file": where} for name, where in sorted(by_mount.items())]
    return rows, held


def _descr_tokens(mod: Mod) -> Dict[str, str]:
    """``token -> the descr_*.txt file it appeared in``, for the safety net.

    Every ``data/descr_*.txt`` is tokenised once (they are the only files that
    plausibly name a battle model outside the EDU), bar :data:`DESCR_SKIP`.
    Membership is then O(1) per entry instead of a scan per name, which matters on
    a 2000-entry modeldb.
    """
    out: Dict[str, str] = {}
    for path in sorted(mod.data.glob("descr_*.txt")):
        if path.name.lower() in DESCR_SKIP or (
                mod.game == "rome" and path.name.lower() == "descr_model_battle.txt"):
            continue                    # on Rome that is where the models are defined
        text = _read_text(path).lower()
        if not text:
            continue
        for tok in set(_TOKEN_RE.findall(text)):
            out.setdefault(tok, path.name)
    return out


def name_mentions(mod: Mod,
                  report: Optional[Callable[[float, str], None]] = None
                  ) -> Dict[str, dict]:
    """``token -> {"file", "lua", "in_comment"}`` - the whole "somebody names it" net.

    Two sources, one lookup: the ``data/descr_*.txt`` token sweep
    (:func:`_descr_tokens`) and every ``.lua`` script in the mod
    (:func:`unittransfer.luascan.scan`). Membership in this dict is what keeps an
    entry off the unused list and what makes :func:`plan_cleanup` refuse to remove
    it, so a name a Lua script uses is protected by exactly the same machinery
    that already protects one a definition file uses - no separate code path to
    forget about.

    A definition file wins the label when both name a token: it is the more
    concrete answer to "why is this still here". The Lua hit is still recorded on
    the row, so the UI can show both.
    """
    # Prime ``Mod.lua_tokens`` by hand rather than just reading it: the first scan
    # is the slow one and it is the one that should drive the progress bar, but
    # every later caller (the cleanup that follows the audit) must get the cache.
    if "lua_tokens" not in mod.__dict__:
        mod.__dict__["lua_tokens"] = luascan.scan(mod, report)
    elif report:
        report(1.0, "")
    out: Dict[str, dict] = {}
    for tok, hit in mod.lua_tokens.items():
        out[tok] = {"file": hit.label(), "lua": True, "in_comment": hit.in_comment}
    for tok, where in _descr_tokens(mod).items():
        row = out.get(tok)
        if row is None:
            out[tok] = {"file": where, "lua": False, "in_comment": False}
        else:
            row["file"] = where            # the .txt is the better explanation
    return out


def mention_file(mentions: Dict[str, Union[dict, str]], name: str) -> str:
    """The "kept because …" label for a name, or ``""`` when nothing names it.

    Takes either mention map. :func:`name_mentions` gives a row per name because
    the UI wants to know whether the hit was a Lua script and whether it was in a
    comment; :func:`_mount_mentions` gives a bare filename, because a mount name
    has spaces and is matched as a whole phrase rather than tokenised, and there
    is nothing more to say about it. Both are legitimate and both get passed
    here, so the label is read out of whichever shape arrived rather than the
    caller having to remember which one it holds.
    """
    row = mentions.get((name or "").lower())
    if not row:
        return ""
    return row if isinstance(row, str) else row["file"]


# ---------------------------------------------------------------------------
# the "footer": what makes two entries interchangeable as a soldier model


def footer_key(e: "modeldb.ModelEntry") -> tuple:
    """Everything after an entry's meshes and skins: animations and the torch.

    Two entries with the same footer are driven by the same skeletons and hold
    the same weapons, which is what has to match before one can stand in for the
    other. Meshes/textures are excluded on purpose - that is exactly the part the
    merge is meant to be free of.
    """
    return (tuple((a.mount_type, a.primary_skeleton, a.secondary_skeleton,
                   tuple(a.pri_weapons), tuple(a.sec_weapons)) for a in e.animations),
            e.torch_index, tuple(round(x, 4) for x in e.torch))


def _entry_files(e: "modeldb.ModelEntry") -> List[str]:
    return list(dict.fromkeys(e.mesh_files() + e.texture_files()))


def _used_files(e: "modeldb.ModelEntry") -> List[str]:
    """Those, and the PBR files M2EX reads beside its textures without a name."""
    files = _entry_files(e)
    return files + [p for f in files for p in modeldb.pbr_beside(f)]


def _norm(rel: str) -> str:
    return (rel or "").replace("\\", "/").strip().lower()


# ---------------------------------------------------------------------------
# audit


def _unit_index(mod: Mod) -> Dict[str, "object"]:
    return mod.edu.by_type()


def merge_candidates(mod: Mod, users: Dict[str, Dict[str, List[str]]],
                     unused: set, mentions: Optional[Dict[str, dict]] = None
                     ) -> List[dict]:
    """Entries only a ``soldier`` line names, paired with an identical-footer twin.

    A unit that also lists ``armour_ug_models`` draws those models, so its
    ``soldier`` entry mostly exists to be named - pointing that line at an entry
    the mod already has frees a whole modeldb slot. Every pairing is a
    *suggestion*: it changes which model the line names, so the UI ticks them one
    by one (that is what the manual checkbox is for).

    A soldier line moved onto an entry the same cleanup then deletes is the one
    outcome M2TW will not start on, so only entries that are *referenced* are
    ever offered to move onto. Being referenced is what keeps an entry off the
    unused list and what makes ``plan_cleanup`` refuse to remove it, so a target
    picked here cannot go anywhere. Twins suggest each other, though, and a merge
    is the single way a referenced entry may still be dropped - so the pairings
    are worked out per footer group rather than one entry at a time. When a group
    has somewhere safe to land the whole group can go; when it does not, one
    member is held back to be the entry the others point at.

    A merge *deletes* its source entry, so anything ``mentions`` protects - a name
    some ``descr_*.txt`` or Lua script uses - is never offered as one. Repointing
    the EDU would not help there: the script still names the entry by string, and
    the entry would no longer be in the file to find.
    """
    entries = mod.modeldb.by_name()
    mentions = mentions or {}
    by_type = _unit_index(mod)
    # Entries worth pointing at, grouped by footer: the ones something in the mod
    # still names. An entry nothing references is a removal away from not being
    # there -- including the ones held back merely because a descr_*.txt mentions
    # them, which never reach the `unused` list but are deletable all the same.
    twins: Dict[tuple, List[str]] = {}
    for e in mod.modeldb.entries:
        slots = users.get(e.name)
        if not (slots and any(slots[k] for k in SLOT_KINDS)):
            continue
        twins.setdefault(footer_key(e), []).append(e.name)

    # Who could be merged at all, before any of them is paired up.
    eligible: List[tuple] = []
    for name, slots in sorted(users.items()):
        if name in unused or not slots["soldier"]:
            continue
        if any(slots[k] for k in OTHER_KINDS):
            continue                      # doing a real job somewhere else
        if name in mentions:
            continue                      # a script or a definition file names it
        entry = entries.get(name)
        if entry is None:
            continue
        eligible.append((name, slots, entry, footer_key(entry)))

    # Per footer group: if some survivor is not itself eligible, everything in
    # the group can point at it. If they are all eligible the group would empty
    # itself out, so the last one keeps its slot and takes the others.
    grouped: Dict[tuple, List[str]] = {}
    for name, _slots, _entry, foot in eligible:
        grouped.setdefault(foot, []).append(name)
    sources: set = set()
    for foot, names in grouped.items():
        anchored = any(n not in names for n in twins.get(foot, []))
        sources.update(names if anchored else names[:-1])

    out: List[dict] = []
    for name, slots, entry, foot in eligible:
        if name not in sources:
            continue
        options = [n for n in dict.fromkeys(twins.get(foot, []))
                   if n != name and n not in sources]
        if not options:
            continue
        units = slots["soldier"]
        # Best twin: one the same unit already lists as an armour upgrade - the
        # unit is already drawing it, so the swap changes nothing on screen.
        own: List[str] = []
        for t in units:
            u = by_type.get(t)
            if u:
                own += [a.lower() for a in u.armour_ug_models]
        preferred = next((n for n in options if n in own), options[0])
        # the picker is capped, so the default has to be inside what it shows
        options = [preferred] + [n for n in options if n != preferred]
        options = options[:12]
        no_upgrades = [t for t in units
                       if not (by_type.get(t) and by_type[t].armour_ug_models)]
        out.append({
            "entry": name,
            "units": units,
            "into": preferred,
            "options": options,
            # per option, not just the default: the picker can be changed, and the
            # "already an armour tier" badge has to follow whatever is picked.
            "own_options": [n for n in options if n in own],
            "own_upgrade": preferred in own,
            "units_without_upgrades": no_upgrades,
            "files": _entry_files(entry),
            "lods": len(entry.lods),
            "skins": len(entry.main_textures),
        })
    return out


def _walk_files(path: Path, rel: str):
    """``(data-relative path, file name, size)`` for every file at or under ``path``.

    ``os.scandir`` rather than ``rglob`` + ``is_file`` + ``stat``: on Windows the
    directory listing already carries each entry's type and size, so a tree of
    100k files costs 100k listing rows instead of 300k system calls.
    """
    try:
        if not path.is_dir():
            if path.is_file():
                yield rel, path.name, path.stat().st_size
            return
    except OSError:
        return
    stack = [(str(path), rel)]
    while stack:
        folder, frel = stack.pop()
        try:
            with os.scandir(folder) as it:
                for e in it:
                    erel = f"{frel}/{e.name}"
                    try:
                        if e.is_dir():
                            stack.append((e.path, erel))
                        elif e.is_file():
                            try:
                                size = e.stat().st_size
                            except OSError:
                                size = 0
                            yield erel, e.name, size
                    except OSError:
                        continue
        except OSError:
            continue


def orphan_files(mod: Mod, referenced: set,
                 report: Optional[Callable[[float, str], None]] = None) -> List[dict]:
    """Files under ``data/unit_models`` that no modeldb entry mentions at all.

    ``report`` is called with ``(fraction done, folder name)`` as the walk moves
    from one top-level folder to the next. That is why the tree is walked a folder
    at a time rather than with a single ``rglob``: this is the slowest part of the
    audit by far (tens of thousands of files on an overhaul), and one silent
    multi-second pause is exactly what the progress bar exists to avoid.
    """
    base = mod.unit_models_dir
    if not base.is_dir():
        return []
    try:
        tops = sorted(base.iterdir(), key=lambda p: p.name.lower())
    except OSError:
        tops = []
    out: List[dict] = []
    total = len(tops) or 1
    base_rel = base.relative_to(mod.data).as_posix()
    for i, top in enumerate(tops):
        if report:
            report(i / total, top.name)
        for rel, name, size in _walk_files(top, f"{base_rel}/{top.name}"):
            # never offer a modeldb (the real one, or somebody's .modeldb backup) -
            # the whole audit is derived from it
            if ".modeldb" in name.lower() or _norm(rel) in referenced:
                continue
            out.append({"rel": rel, "size": size})
    if report:
        report(1.0, "")
    out.sort(key=lambda x: x["rel"].lower())
    return out


def audit(mod: Mod, scan_orphans: bool = True, progress: Progress = None) -> dict:
    """Everything the cleanup dialog needs, in one pass over the mod.

    The percentages handed to ``progress`` are the shares each phase really takes
    on a big mod - parsing the modeldb and walking ``unit_models`` are most of the
    wait, and the walk reports its own way through as it goes.
    """
    say = _reporter(progress)
    say(3, "reading units, mounts, characters and campaign scripts")
    users = entry_users(mod)
    say(8, "reading data/descr_*.txt and the mod's .lua scripts")
    mentions = name_mentions(
        mod, lambda frac, where: say(8 + 12 * frac,
                                     f"reading .lua scripts{' - ' + where if where else ''}"))
    lua_count = len(mod.lua_files)
    say(20, "parsing battle_models.modeldb")
    entries = mod.modeldb.by_name()

    say(42, "listing the files every entry names")
    referenced_files = set()
    for e in mod.modeldb.entries:
        referenced_files.update(_norm(f) for f in _used_files(e))

    say(48, f"checking {len(entries)} entries for references")
    counts = name_counts(mod)
    unused: List[dict] = []
    unused_names: set = set()
    mentioned: List[dict] = []
    seen: set = set()
    for e in mod.modeldb.entries:
        if e.name in seen:
            continue                    # duplicate names are one piece of work
        seen.add(e.name)
        slots = users.get(e.name)
        if slots and any(slots[k] for k in SLOT_KINDS):
            continue
        row = mentions.get(e.name)
        if row:
            # named in a definition file we don't parse, in a comment in one we do,
            # or by a Lua script - keep it and say where, rather than guess it is
            # really dead
            mentioned.append({"entry": e.name, "file": row["file"],
                              "lua": row["lua"], "in_comment": row["in_comment"]})
            continue
        if e.first_entry_pad:
            mentioned.append({"entry": e.name, "file": "(padded first entry - never removed)",
                              "lua": False, "in_comment": False})
            continue
        unused_names.add(e.name)
        files = _entry_files(e)
        unused.append({"entry": e.name, "lods": len(e.lods),
                       "skins": len(e.main_textures), "files": files,
                       "copies": counts[e.name],
                       "on_disk": sum(1 for f in files if (mod.data / f).is_file())})

    say(56, "looking for entries with an identical twin")
    merges = merge_candidates(mod, users, unused_names, mentions)
    say(60, "walking data/unit_models")
    orphans = orphan_files(
        mod, referenced_files,
        lambda frac, where: say(60 + 25 * frac,
                                f"walking data/unit_models{'/' + where if where else ''}"),
    ) if scan_orphans else []
    say(85, "checking mounts no unit rides")
    dead_mounts, held_mounts = mount_audit(
        mod, users, mentions,
        lambda frac, where: say(85 + 14 * frac,
                                f"checking mounts no unit rides{' - ' + where if where else ''}"))
    say(100, "done")
    _log_audit(mod, entries, unused, mentioned, orphans, dead_mounts, lua_count)
    return {
        "mod": mod.name,
        "root": str(mod.root),
        "entry_count": len(mod.modeldb.entries),
        "unused": unused,
        "mentioned": mentioned,
        "merges": merges,
        "orphans": orphans,
        "orphan_bytes": sum(o["size"] for o in orphans),
        "referenced_files": len(referenced_files),
        "unused_mounts": dead_mounts,
        "mentioned_mounts": held_mounts,
        "campaign_files": [campaign_label(mod, p) for p in campaign_files(mod)],
        # the Lua safety net, so the dialog can say what it protected and why
        "lua_files": lua_count,
        "lua_kept": [m for m in mentioned if m.get("lua")],
        "eop_units": len(mod.edu.eop_units),
        "eop_dirs": [str(p) for p in mod.eop_dirs],
    }


def _log_audit(mod: Mod, entries: dict, unused: List[dict], mentioned: List[dict],
               orphans: List[dict], dead_mounts: List[dict], lua_count: int) -> None:
    """What the scan looked at and what it concluded, in full.

    The cleanup is the one job that *deletes*, so "what got detected" has to be
    recoverable from the log without re-running anything: which nets were cast
    (and over how many files), what each net caught, and - the part that matters
    when a mod breaks - the name of every entry the scan called dead. If a report
    says the cleanup removed something it needed, this block is where the entry
    either appears as protected (so the bug is elsewhere) or does not.
    """
    campaign = [campaign_label(mod, p) for p in campaign_files(mod)]
    descr = [p.name for p in sorted(mod.data.glob("descr_*.txt"))
             if p.name.lower() not in DESCR_SKIP]
    # A row carries lua=True when a script names the entry, but `name_mentions`
    # relabels it with a definition file when one names it too (the .txt is the
    # better explanation). So "a script names it" and "the script is the ONLY
    # thing keeping it" are different sets, and only the second is a case where
    # dropping the Lua net would have deleted something.
    lua_named = [m for m in mentioned if m.get("lua")]
    lua_only = [m for m in lua_named if str(m.get("file", "")).lower().endswith(
        (".lua", ".lua (in a comment)")) or ".lua:" in str(m.get("file", ""))]
    log.info("BMDB   audit of %s - %d entries, %d unused, %d protected, "
             "%d orphan files, %d dead mounts",
             mod.name, len(entries), len(unused), len(mentioned),
             len(orphans), len(dead_mounts))
    block("  scanned for references:", [
        f"export_descr_unit.txt + {len(mod.edu.eop_units)} M2TWEOP unit(s)",
        "descr_mount.txt, descr_character.txt",
        f"{len(campaign)} campaign file(s): " + (", ".join(campaign) or "(none)"),
        f"{len(descr)} data/descr_*.txt token-scanned"
        + (f" (skipped: {', '.join(sorted(DESCR_SKIP))})" if DESCR_SKIP else ""),
        f"{lua_count} .lua script(s) under {mod.root} - token + phrase scan, "
        "comments included",
    ])
    if lua_only:
        block(f"  a .lua script is the ONLY thing keeping these ({len(lua_only)}) - "
              "without the Lua scan the cleanup would have offered to delete them:",
              [f"{m['entry']}  <- {m['file']}" for m in lua_only])
    both = [m for m in lua_named if m not in lua_only]
    if both:
        block(f"  named by a .lua script AND by a definition file ({len(both)}):",
              [f"{m['entry']}  <- {m['file']} (a script names it too)" for m in both],
              level=logging.DEBUG)
    block(f"  protected, all reasons ({len(mentioned)}):",
          [f"{m['entry']}  <- {m['file']}" for m in mentioned] or ["(none)"],
          level=logging.DEBUG)
    block(f"  nothing references these ({len(unused)}):",
          [f"{u['entry']}  - {len(u['files'])} file(s), {u['on_disk']} on disk"
           + (f", {u['copies']} duplicate blocks" if u["copies"] > 1 else "")
           for u in unused] or ["(none)"], level=logging.DEBUG)


# ---------------------------------------------------------------------------
# entry browsing (bmdb mode's list + one entry's editor payload)


def name_counts(mod: Mod) -> Dict[str, int]:
    """How many entry blocks each name owns.

    Real mods do ship a modeldb with the same name twice (an entry pasted in
    again over the years). Nothing can tell the copies apart - a unit names a
    model by string - so every part of this module works per *name* and reports
    the copy count, rather than pretending they are separate models.
    """
    out: Dict[str, int] = {}
    for e in mod.model_view.entries:
        out[e.name] = out.get(e.name, 0) + 1
    return out


def overview(mod: Mod, progress: Progress = None) -> dict:
    """Every entry in the mod, light enough to render a few thousand rows.

    Several seconds on a big mod - the modeldb parse alone is most of it - so it
    takes the same ``(percent, label)`` sink the audit does and the page shows a
    real bar instead of a frozen "Reading…".
    """
    report = _reporter(progress)
    report(4, "parsing battle_models.modeldb")
    entries = mod.model_view.entries
    report(30, "finding what uses each entry")
    users = entry_users(mod)
    report(60, "scanning the files that name entries by string")
    mentions = name_mentions(mod)
    counts = name_counts(mod)
    report(80, f"building {len(entries)} row(s)")
    # 95a: what the gallery filters on - the EDU category and class of every
    # unit that uses an entry, read once rather than per row
    unit_kinds: Dict[str, Tuple[set, set]] = {}
    for u in mod.edu.units:
        for n in u.model_names():
            cats, classes = unit_kinds.setdefault(n.lower(), (set(), set()))
            if u.category:
                cats.add(u.category.lower())
            if getattr(u, "class_type", ""):
                classes.add(u.class_type.lower())
    rows, seen = [], set()
    total = len(entries) or 1
    for i, e in enumerate(entries):
        if i and not i % 400:
            report(80 + 18 * i / total, f"{len(rows)} entries")
        if e.name in seen:
            continue                       # one row per name, not per copy
        seen.add(e.name)
        slots = users.get(e.name) or {k: [] for k in SLOT_KINDS}
        refs = [w for k in SLOT_KINDS for w in slots[k]]
        # a name no slot uses but a descr_*.txt or a .lua still mentions is NOT
        # unused - say which file, so the row explains itself instead of looking blank
        row = mentions.get(e.name) if not refs else None
        mention = row["file"] if row else ""
        rows.append({
            "name": e.name,
            "lods": len(e.lods),
            "skins": len(e.main_textures),
            "used_by": refs[:12],
            "use_count": len(refs),
            "kinds": [k for k in SLOT_KINDS if slots[k]],
            "mentioned_in": mention,
            "mentioned_in_lua": bool(row and row["lua"]),
            "copies": counts[e.name],
            "unused": not refs and not mention and not e.first_entry_pad,
            "folder": edit.folder_base(e),
            # 95a: the gallery's filters
            "factions": sorted({t.faction.lower() for t in e.main_textures if t.faction}),
            "categories": sorted(unit_kinds.get(e.name.lower(), (set(), set()))[0]),
            "classes": sorted(unit_kinds.get(e.name.lower(), (set(), set()))[1]),
            "mounts": sorted({(a.mount_type or "none").lower() for a in e.animations}),
            "skeletons": sorted({a.primary_skeleton for a in e.animations if a.primary_skeleton}),
        })
    report(100, "done")
    # 95b: the same models grouped by the unit that uses them, for Unit entries
    units = [{"type": u.type, "category": (u.category or "").lower(),
              "class": (getattr(u, "class_type", "") or "").lower(),
              "soldier": (u.soldier_model or "").lower(),
              "officers": [o.lower() for o in u.officers],
              "upgrades": [a.lower() for a in u.upgrade_models]}
             for u in mod.edu.units if u.soldier_model]
    return {"mod": mod.name, "count": len(entries), "names": len(rows),
            "entries": rows, "units": units, "all_factions": edit.all_mod_factions(mod),
            # entries that do not read, when the file is only good to look at
            "skipped": getattr(mod.model_view, "skipped", [])}


def skeleton_index(mod: Mod) -> dict:
    """Every modeldb entry keyed by the animation skeleton(s) it uses.

    Swapping a unit's ``soldier`` model swaps its animation set with it, so the
    question when picking one is nearly always "which entries move like this one
    already does?" - and nothing in the game files answers it. The modeldb does,
    one ``skeleton`` line at a time, across a few thousand entries.
    """
    users = entry_users(mod)
    rows, seen = [], set()
    tally: Dict[str, int] = {}
    for e in mod.modeldb.entries:
        if not e.name or e.name in seen or e.first_entry_pad:
            continue
        seen.add(e.name)
        skels = sorted({s for s in e.skeletons() if s})
        for s in skels:
            tally[s] = tally.get(s, 0) + 1
        slots = users.get(e.name) or {}
        rows.append({
            "name": e.name,
            "skeletons": skels,
            "lods": len(e.lods),
            "skins": len(e.main_textures),
            "used_by": sum(len(v) for v in slots.values()),
            "kinds": [k for k in SLOT_KINDS if slots.get(k)],
        })
    return {
        "mod": mod.name,
        "skeletons": [{"name": s, "entries": n}
                      for s, n in sorted(tally.items(), key=lambda kv: (-kv[1], kv[0]))],
        "entries": rows,
    }


def entry_detail(mod: Mod, name: str) -> dict:
    """One entry in the shape the editor's model card renders."""
    # a file that only opens to look at still shows its entry; saving it is refused
    view = mod.model_view
    entry = view.by_name().get((name or "").lower())
    if entry is None:
        raise KeyError(_i18n.msg("eng.bmdb.model_entry_not_found_in", "model entry {name} not found in {name2}", name=repr(name), name2=mod.name))
    slots = entry_users(mod).get(entry.name) or {k: [] for k in SLOT_KINDS}
    refs = [w for k in SLOT_KINDS for w in slots[k]]
    labels = [f"{k}: {', '.join(short_referrer(w) for w in slots[k][:3])}"
              f"{'…' if len(slots[k]) > 3 else ''}"
              for k in SLOT_KINDS if slots[k]]
    payload = edit.model_payload(entry, labels, refs, mod=mod)
    all_factions = edit.all_mod_factions(mod)
    return {
        "mod": mod.name,
        "model": payload,
        "model_names": sorted(view.by_name().keys()),
        "skeleton_names": sorted(view.all_skeletons()),
        "all_factions": all_factions,
        "faction_names": {f: mod.faction_names.get(f.lower(), "") for f in all_factions},
        # tokens the roster does not define: still offered (they are in the file)
        # but marked, rather than passed off as factions the mod has
        "unknown_factions": edit.unknown_mod_factions(mod),
        "entry_count": len(view.entries),
    }



# ---------------------------------------------------------------------------
# faction skin coverage - "fix ownership"


#: The two answers to "which factions should this entry have a skin for".
#:
#: ``units`` is the honest one: an entry needs a record for every faction that
#: can actually field a unit drawn with it, which is the union of those units'
#: ``ownership`` lines. ``all`` is the blunt one a modder reaches for when a
#: model is meant to be usable by anybody - every faction slot in the roster.
OWNERSHIP_MODES = ("units", "all")


def unit_factions(mod: Mod) -> Dict[str, List[str]]:
    """``entry name -> the faction slots the units drawn with it are owned by``.

    Every model slot a unit names counts - ``soldier``, ``officer`` and every
    ``armour_ug_models`` tier - because all of them are drawn on the field for
    that unit's owner, so all of them need that owner's skin.

    ``slave`` is included on purpose: it is a real texture record (the generic
    rebel skin) and a rebel unit whose entry has none is exactly the gap this is
    for. What is NOT included is an ownership token the faction roster does not
    define - an ownership line may name a *culture*, and writing a culture into
    the modeldb as if it were a faction would be inventing a skin nobody can
    use. :func:`unknown_ownership` reports those instead.
    """
    slots = set(edit.mod_faction_slots(mod))
    out: Dict[str, List[str]] = {}
    for u in mod.edu.units:
        own = [f for f in dict.fromkeys(x.lower() for x in u.ownership)
               if not slots or f in slots]
        if not own:
            continue
        for name in u.model_names():
            seen = out.setdefault(name, [])
            for f in own:
                if f not in seen:
                    seen.append(f)
    return out


def unknown_ownership(mod: Mod) -> Dict[str, List[str]]:
    """``token -> the units that name it``, for ownership tokens with no faction slot.

    Reported rather than added. There is no way to tell a typo from a culture
    name from a faction the roster forgot, and all three would put a record in
    the modeldb that no faction ever reads.
    """
    slots = set(edit.mod_faction_slots(mod))
    out: Dict[str, List[str]] = {}
    if not slots:
        return out
    for u in mod.edu.units:
        for f in dict.fromkeys(x.lower() for x in u.ownership):
            if f not in slots:
                out.setdefault(f, []).append(u.type)
    return out


def _record_bytes(e: "modeldb.ModelEntry") -> int:
    """Roughly what one more faction record costs this entry, both groups over.

    An added record is a clone of an existing one, so an existing one's size is
    the new one's size. Used only to tell the dialog how much bigger the modeldb
    gets: M2TW loads the whole file into memory and a mod near the ceiling has to
    know that before it presses the button, not after.
    """
    first = e.main_textures[:1]
    per = sum(len(t.faction) + len(t.texture or "") + len(t.normal or "")
              + len(t.sprite or "") + 12 for t in first) or 60
    return per * (2 if e.attach_textures else 1)


def ownership_audit(mod: Mod, mode: str = "units",
                    progress: Progress = None) -> dict:
    """Which entries are short of a faction skin, and which factions they are.

    One row per entry that would gain something. Entries already covered are
    counted and not listed - on a mod where the answer is "nothing to do" the
    dialog should say so in one line rather than in two thousand.
    """
    say = _reporter(progress)
    mode = mode if mode in OWNERSHIP_MODES else "units"
    say(4, "reading the faction roster")
    slots = edit.mod_faction_slots(mod)
    say(10, "parsing battle_models.modeldb")
    entries = mod.modeldb.by_name()
    say(30, "reading which factions own the units")
    wanted_by_entry = unit_factions(mod)
    unknown = unknown_ownership(mod)

    rows: List[dict] = []
    covered = no_unit = no_record = 0
    added_total = bytes_total = 0
    seen: set = set()
    say(55, f"checking {len(entries)} entries for missing faction skins")
    for e in mod.modeldb.entries:
        if e.name in seen:
            continue                        # duplicate names are one piece of work
        seen.add(e.name)
        have = [t.faction.lower() for t in e.main_textures]
        if not have:
            no_record += 1                  # nothing to clone a new record FROM
            continue
        used = wanted_by_entry.get(e.name, [])
        want = slots if mode == "all" else used
        missing = [f for f in dict.fromkeys(want) if f and f not in have]
        if not missing:
            if not used:
                no_unit += 1                # no unit is drawn with it at all
            else:
                covered += 1
            continue
        grew = _record_bytes(e) * len(missing)
        added_total += len(missing)
        bytes_total += grew
        rows.append({
            "entry": e.name,
            "have": len(have),
            "missing": missing,
            "bytes": grew,
            "used_by": sorted({u.type for u in mod.edu.units
                               if e.name in u.model_names()})[:12],
        })
    say(100, "done")
    out = {
        "mod": mod.name,
        "mode": mode,
        "entry_count": len(entries),
        "slots": slots,
        "slot_count": len(slots),
        "has_roster": bool(slots),
        "rows": rows[:1500],
        "row_count": len(rows),
        "added_records": added_total,
        "bytes": bytes_total,
        "modeldb_bytes": (mod.modeldb_path.stat().st_size
                          if mod.modeldb_path.is_file() else 0),
        "covered": covered,
        "no_unit": no_unit,
        "no_records": no_record,
        "unknown_ownership": [{"faction": f, "units": u[:8], "count": len(u)}
                              for f, u in sorted(unknown.items())],
    }
    log.info("BMDB   ownership audit %s (%s): %d of %d entries short of a faction "
             "skin, %d record(s) to add, about %d bytes; %d covered, %d used by no "
             "unit, %d with no texture record to clone from",
             mod.name, mode, len(rows), len(entries), added_total, bytes_total,
             covered, no_unit, no_record)
    return out


def ownership_edits(mod: Mod, mode: str = "units",
                    only: Optional[Sequence[str]] = None) -> List[dict]:
    """The ``model_edits`` payload that adds the missing records.

    Built here rather than in the page for two reasons: the page would otherwise
    have to be told every entry's current faction list - thirty tokens times two
    thousand entries - and, more to the point, the list has to be re-derived from
    the mod at the moment of writing rather than from an audit that may be older
    than the file it describes.

    The value handed over is ``current + missing``, in that order. It goes
    through :func:`unittransfer.edit.plan_bmdb` exactly as the model card's own
    faction checklist does - one engine, so this inherits the backup, the undo,
    the "an entry needs at least one record" guard and the padded-first-entry
    handling rather than reimplementing any of them. Because nothing is ever
    dropped from the list, that path can only append.
    """
    slots = edit.mod_faction_slots(mod)
    wanted_by_entry = {} if mode == "all" else unit_factions(mod)
    pick = {str(n).lower() for n in only} if only is not None else None
    edits: List[dict] = []
    seen: set = set()
    for e in mod.modeldb.entries:
        if e.name in seen or (pick is not None and e.name not in pick):
            continue
        seen.add(e.name)
        have = [t.faction.lower() for t in e.main_textures]
        if not have:
            continue
        want = slots if mode == "all" else wanted_by_entry.get(e.name, [])
        missing = [f for f in dict.fromkeys(want) if f and f not in have]
        if not missing:
            continue
        edits.append({"entry": e.name, "factions": have + missing})
    return edits


# ---------------------------------------------------------------------------
# cleanup: plan


@dataclass
class CleanupRequest:
    target: str                                   # absolute folder the assets move to
    entries: List[str] = field(default_factory=list)      # unused entries to remove
    merges: List[dict] = field(default_factory=list)      # [{"entry", "into"}] accepted
    orphans: List[str] = field(default_factory=list)      # data-relative files to move out
    mounts: List[str] = field(default_factory=list)       # descr_mount.txt blocks to drop
    keep_shared_files: bool = True                # never move a file a kept entry uses


def cleanup_request_from_dict(d: dict) -> CleanupRequest:
    return CleanupRequest(
        target=(d.get("target") or "").strip(),
        entries=[str(x).lower() for x in (d.get("entries") or [])],
        merges=[{"entry": str(m.get("entry") or "").lower(),
                 "into": str(m.get("into") or "").lower()}
                for m in (d.get("merges") or []) if m.get("entry") and m.get("into")],
        orphans=[str(x).replace("\\", "/") for x in (d.get("orphans") or [])],
        mounts=[str(x) for x in (d.get("mounts") or []) if str(x).strip()],
        keep_shared_files=bool(d.get("keep_shared_files", True)),
    )


@dataclass
class CleanupPlan:
    mod: Mod
    request: CleanupRequest
    target: Optional[Path] = None
    entry_deletes: List[str] = field(default_factory=list)
    merges: List[Tuple[str, str]] = field(default_factory=list)   # (entry, into)
    edu_text: str = ""                            # "" = the EDU is not rewritten
    # M2TWEOP unit files a soldier merge repoints: {absolute path: new text}. An
    # EOP unit names battle models exactly like an EDU one, so a merge has to
    # follow it into its own file.
    eop_texts: Dict[str, str] = field(default_factory=dict)
    mount_text: str = ""                          # "" = descr_mount.txt is not rewritten
    mount_deletes: List[str] = field(default_factory=list)
    exports: List[Tuple[Path, str]] = field(default_factory=list)  # (src abs, rel in export)
    deletes: List[str] = field(default_factory=list)               # rel under data/
    kept_files: List[str] = field(default_factory=list)            # shared, left in place
    orphan_count: int = 0
    orphan_bytes: int = 0
    changes: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    errors: List[str] = field(default_factory=list)

    @property
    def modeldb_touched(self) -> bool:
        return bool(self.entry_deletes)

    def summary(self) -> str:
        lines = [f"clean up {self.mod.name}'s battle_models.modeldb"]
        lines += ["  " + c for c in self.changes]
        lines += ["  ! " + w for w in self.warnings]
        return "\n".join(lines)


def _resolve_target(mod: Mod, raw: str) -> Tuple[Optional[Path], str]:
    """The export folder as an absolute path, refusing anywhere inside the mod.

    Exporting into the mod would move files from one part of it to another and
    then hand back a folder that is itself part of the mod - the opposite of
    taking the weight off it.
    """
    if not raw:
        return None, "choose a folder to move the unused assets into"
    try:
        target = Path(raw).expanduser().resolve()
    except OSError as exc:
        return None, f"bad destination: {exc}"
    if target == mod.root.resolve() or mod.root.resolve() in target.parents:
        return None, (f"'{target}' is inside {mod.name} - pick a folder outside the mod, "
                      "otherwise the files never actually leave it")
    if target.exists() and not target.is_dir():
        return None, f"'{target}' is a file, not a folder"
    return target, ""


def plan_cleanup(mod: Mod, req: CleanupRequest) -> CleanupPlan:
    """Work out exactly what a cleanup would remove, move and rewrite."""
    plan = CleanupPlan(mod=mod, request=req)
    target, err = _resolve_target(mod, req.target)
    plan.target = target
    if err:
        plan.errors.append(err)

    entries = mod.modeldb.by_name()
    # Removing an entry something still names breaks the game on load, so the
    # request is re-checked against the mod rather than trusted: a scan can be
    # older than the mod it describes. A `soldier` reference counts like any
    # other - the merge pass below is the only way a referenced entry may go, and
    # only because it repoints that soldier line first.
    users = entry_users(mod)
    # The same re-check for the "somebody merely names it" net, Lua included. This
    # is the last line of defence rather than a duplicate of the audit: the audit
    # decides what to *offer*, this decides what may actually be written, and a
    # request can arrive from an older scan, a saved selection, or the CLI.
    mentions = name_mentions(mod)

    # ---- mounts nothing rides: dropped from descr_mount.txt FIRST, because that
    # is what takes the "mount" referrer off their model and lets the entry go.
    _plan_mounts(plan, users)

    merging = {m["entry"] for m in req.merges}
    doomed: List[str] = []
    for name in dict.fromkeys(req.entries):
        e = entries.get(name)
        if e is None:
            plan.warnings.append(_i18n.msg("eng.bmdb.is_not_in_this_mods_modeldb", "'{name}' is not in this mod's modeldb - skipped", name=name))
            continue
        if e.first_entry_pad:
            plan.warnings.append(edit.pad_entry_kept(name))
            continue
        held = mentions.get(name)
        if held:
            plan.warnings.append(_kept_by_mention(name, held))
            continue
        used = describe_users(users, name)
        if used:
            # merges add their own entry to `doomed`, but only once the pairing
            # has passed every check below - being asked for is not enough.
            if name not in merging:
                slots = users.get(name) or {}
                only_mounts = bool(slots.get("mount")) and not any(
                    slots.get(k) for k in SLOT_KINDS if k != "mount")
                if only_mounts:
                    plan.warnings.append(_i18n.msg(
                        "eng.bmdb.still_used_kept_tick_mount",
                        "'{name}' is still {used} - kept, removing it would stop the game "
                        "loading. Tick that mount for removal too and the entry comes "
                        "free with it.", name=name, used=used))
                else:
                    plan.warnings.append(_i18n.msg(
                        "eng.bmdb.still_used_kept_rescan",
                        "'{name}' is still {used} - kept, removing it would stop the game "
                        "loading. Re-scan the mod to pick it up as a merge.",
                        name=name, used=used))
            continue
        doomed.append(name)

    # ---- accepted soldier merges: repoint the EDU, then the entry joins the pile
    model_map: Dict[str, str] = {}
    for m in req.merges:
        name, into = m["entry"], m["into"]
        if name not in entries:
            plan.warnings.append(_i18n.msg("eng.bmdb.is_not_in_this_mods_modeldb_2", "'{name}' is not in this mod's modeldb - merge skipped", name=name))
            continue
        if name in mentions:
            # A merge deletes `name`. Repointing the EDU does not help a script
            # that names it by string, so this pairing can never be safe.
            plan.warnings.append(_kept_by_mention(name, mentions[name], merge=True))
            continue
        if into not in entries:
            plan.errors.append(_i18n.msg("eng.bmdb.is_not_in_this_mods_modeldb_3", "'{into}' is not in this mod's modeldb", into=into))
            continue
        if entries[name].first_entry_pad:
            plan.warnings.append(edit.pad_entry_kept(name))
            continue
        if into == name or into in merging or into in doomed:
            # Repointing a soldier line at something this same cleanup deletes
            # leaves it naming a model that is not in the file - exactly the
            # error the game refuses to start on. Footer twins suggest each
            # other, so a mutual pair is the way this happens.
            plan.errors.append(
                _i18n.msg("eng.bmdb.would_be_pointed_at_which_this", "'{name}' would be pointed at '{into}', which this cleanup also removes - untick one of the two, they are twins of each other", name=name, into=into))
            continue
        if footer_key(entries[name]) != footer_key(entries[into]):
            plan.errors.append(
                _i18n.msg("eng.bmdb.and_no_longer_have_the_same", "'{name}' and '{into}' no longer have the same animations/torch footer - re-run the scan", name=name, into=into))
            continue
        model_map[name] = into
        plan.merges.append((name, into))
        if name not in doomed:
            doomed.append(name)

    if model_map:
        blocks, touched = {}, []
        for u in mod.edu.units:
            if u.soldier_model and u.soldier_model.lower() in model_map:
                blocks[u.type] = edu_set_soldier(
                    u.raw, model_map[u.soldier_model.lower()])
                touched.append(u.type)
            # An entry only reachable through `soldier` cannot appear in another
            # slot - but a *different* unit could still name it, so anything left
            # pointing at a merged entry is a hard error rather than a silent break.
            leftovers = [m for m in u.model_names()
                         if m in model_map and m != (u.soldier_model or "").lower()]
            if leftovers:
                plan.errors.append(
                    _i18n.msg("eng.bmdb.still_names_outside_its_soldier_line", "'{type}' still names {leftovers} outside its soldier line - that entry cannot be merged away", type=u.type, leftovers=', '.join(sorted(set(leftovers)))))
        if touched:
            # An M2TWEOP unit's soldier line is in that unit's own file, so the
            # repoint is split across the EDU and whichever EOP files are involved.
            split = eop.compose(mod, eop.edited(mod.edu.units, blocks))
            plan.edu_text = split.main
            plan.eop_texts = dict(split.files)
            for name, into in plan.merges:
                plan.changes.append(f"soldier model '{name}' -> '{into}'")
            plan.changes.append(
                f"{len(touched)} unit(s) rewritten: {', '.join(touched[:5])}"
                f"{'…' if len(touched) > 5 else ''}")
            for key in split.files:
                plan.changes.append(f"EOP unit file rewritten: {eop.rel_to_root(mod, key)}")

    plan.entry_deletes = doomed
    if doomed:
        # a name can own more than one block in the file; removing the name
        # removes every copy of it, so say what the file will really lose
        counts = name_counts(mod)
        blocks = sum(counts.get(n, 0) for n in doomed)
        total = len(mod.modeldb.entries)
        plan.changes.append(f"{len(doomed)} entr{'y' if len(doomed) == 1 else 'ies'} "
                            f"removed from battle_models.modeldb "
                            f"({total} -> {total - blocks})")
        extra = blocks - len(doomed)
        if extra:
            plan.changes.append(
                f"{extra} of those {'is a duplicate copy' if extra == 1 else 'are duplicate copies'}"
                " of a name already on the list - nothing can tell the copies apart, so all go")

    # ---- files: only the ones no surviving entry still uses
    drop = set(doomed)
    kept_files = set()
    for e in mod.modeldb.entries:
        if e.name not in drop:
            kept_files.update(_norm(f) for f in _used_files(e))

    seen: set = set()
    for name in doomed:
        for rel in _used_files(entries[name]):
            key = _norm(rel)
            if key in seen:
                continue
            seen.add(key)
            if key in kept_files:
                plan.kept_files.append(rel)
                continue
            src = mod.data / rel
            if not src.is_file():
                continue
            plan.exports.append((src, f"data/{rel}"))
            plan.deletes.append(rel)
    if plan.exports:
        plan.changes.append(f"{len(plan.exports)} asset file(s) moved to the export folder")
    if plan.kept_files:
        plan.changes.append(f"{len(plan.kept_files)} file(s) left in the mod - "
                            "entries that stay still use them")
    if any(f.lower().endswith(".spr") for _s, f in plan.exports):
        plan.warnings.append(
            _i18n.msg("eng.bmdb.sprite_spr_files_were_exported_their", "sprite (.spr) files were exported - their companion sprite sheet is not named in the modeldb, so check data/unit_sprites before deleting anything from the export folder by hand."))

    # ---- files nothing in the modeldb mentions
    for rel in dict.fromkeys(req.orphans):
        src = mod.data / rel
        if not src.is_file():
            plan.warnings.append(_i18n.msg("eng.bmdb.data_is_not_on_disk_skipped", "data/{rel} is not on disk - skipped", rel=rel))
            continue
        try:
            plan.orphan_bytes += src.stat().st_size
        except OSError:
            pass
        plan.exports.append((src, f"{UNUSED_SUBDIR}/data/{rel}"))
        plan.deletes.append(rel)
        plan.orphan_count += 1
    if plan.orphan_count:
        plan.changes.append(
            f"{plan.orphan_count} file(s) no entry mentions moved to "
            f"{UNUSED_SUBDIR}/ ({plan.orphan_bytes / 1048576:.1f} MB)")

    if not (plan.entry_deletes or plan.exports or plan.mount_deletes):
        plan.changes.append("nothing to clean up")
    return plan


def _plan_mounts(plan: CleanupPlan, users: Dict[str, Dict[str, List[str]]]) -> None:
    """Work out the descr_mount.txt rewrite, and strip the referrers it removes.

    Mutates ``users`` in place: a mount that is going stops counting as a reason to
    keep its model, which is the whole point of offering the removal. Everything is
    re-checked against the mod - a unit that started riding the mount since the scan
    keeps it, because a dangling ``mount`` line stops the unit appearing at all, and
    so does a mount some ``descr_*.txt`` or Lua script names.

    The mention scan is only run when mounts were actually ticked: it reads every
    ``descr_*.txt`` and every script in the mod, and a cleanup that touches no
    mounts should not pay for that on each preview.
    """
    mod, req = plan.mod, plan.request
    if not req.mounts:
        return
    by_type = {m.type.lower(): m for m in mod.mount_file.mounts if m.type}
    ridden = ridden_mounts(mod)
    mentions = {k.lower(): v for k, v in _mount_mentions(mod).items()}
    keep: List[str] = []
    for want in dict.fromkeys(m.strip().lower() for m in req.mounts):
        mount = by_type.get(want)
        if mount is None:
            plan.warnings.append(_i18n.msg("eng.bmdb.mount_is_not_in_this_mods", "mount '{want}' is not in this mod's descr_mount.txt - skipped", want=want))
            continue
        if want in mentions:
            plan.warnings.append(
                _i18n.msg("eng.bmdb.mount_is_named_in_kept_nothing", "mount '{type}' is named in {mentions} - kept. Nothing in the EDU rides it, but that file does, so removing the block would break whatever reads it.", type=mount.type, mentions=mentions[want]))
            continue
        if want in ridden:
            riders = [u.type for u in mod.edu.units if u.mount.lower() == want]
            plan.warnings.append(
                _i18n.msg("eng.bmdb.mount_is_ridden_by_kept_removing", "mount '{type}' is ridden by {riders}{x} - kept, removing it would leave those units with a mount that does not exist", type=mount.type, riders=', '.join(riders[:3]), x='…' if len(riders) > 3 else ''))
            continue
        keep.append(mount.type)
    if not keep:
        return

    drop = {t.lower() for t in keep}
    plan.mount_deletes = keep
    plan.mount_text = mod.mount_file.preamble + "".join(
        m.raw for m in mod.mount_file.mounts if m.type.lower() not in drop)
    for slots in users.values():
        slots["mount"] = [w for w in slots["mount"]
                          if short_referrer(w).lower() not in drop]
    plan.changes.append(
        f"{len(keep)} mount{'' if len(keep) == 1 else 's'} removed from descr_mount.txt: "
        f"{', '.join(keep[:5])}{'…' if len(keep) > 5 else ''}")


def removed_mounts_text(mod: Mod, names: Sequence[str]) -> str:
    """The removed descr_mount.txt blocks, verbatim, for the export folder."""
    drop = {n.lower() for n in names}
    return "".join(m.raw for m in mod.mount_file.mounts if m.type.lower() in drop)


def edu_set_soldier(block: str, name: str) -> str:
    """Point a unit block's ``soldier`` line at ``name`` (rest of the line kept)."""
    return edu_mod.set_model_slot(block, "soldier", name)


# ---------------------------------------------------------------------------
# cleanup: the standalone modeldb written next to the exported files


def export_modeldb_text(mod: Mod, names: Sequence[str]) -> str:
    """A loadable modeldb holding only ``names``, in their original file order.

    Reuses each entry's verbatim source text, so the export is byte-identical to
    what was cut out of the mod - that is what makes copying it back safe.
    """
    drop = {n.lower() for n in names}
    kept = [e for e in mod.modeldb.entries if e.name in drop]
    src = mod.modeldb
    blank = src.blank_raw
    if not blank and not (kept and kept[0].first_entry_pad):
        # This mod's file has no `blank` sentinel, so its own first entry carries
        # the reserved padding. Whatever we exported does not, so give the export
        # a sentinel of its own instead - otherwise nothing could read it back.
        blank = "5 blank" + " 0" * 39 + "\n"
    db = modeldb.ModelDb(header_ints=list(src.header_ints), blank_raw=blank,
                         entries=kept, trailing=src.trailing, header_raw="")
    return db.to_text()


_README = """\
Unit Transfer - battle-model cleanup export
===========================================

Moved out of: {mod}
When:         {when}

  {db}
      A standalone battle_models.modeldb holding ONLY the {n} entries that were
      removed. Not called battle_models.modeldb on purpose, so it can never
      overwrite a real one by accident.

  data\\...
      The mesh / texture / sprite files those entries used, in the same layout
      they had inside the mod. To put them back, copy this "data" folder over
      the mod's own data folder and paste the entries from {db} back into the
      mod's battle_models.modeldb (and fix the entry count in its header line).

  {unused}\\data\\...
      Files that were sitting under data\\unit_models but were not named by ANY
      entry in the modeldb, removed or kept. Nothing referenced them.

  {mounts}
      The {nm} descr_mount.txt block(s) that were removed, verbatim. No unit in the
      mod had a "mount" line naming them. Paste them back into data\\descr_mount.txt
      to restore them.

Undo: the removal itself is in the tool's log (the clock button) - "Undo" puts
every removed file and the original modeldb / export_descr_unit.txt back. This
folder is a copy and is never touched by Undo, so it is safe to keep or delete.
"""


# ---------------------------------------------------------------------------
# cleanup: apply


def apply_cleanup(plan: CleanupPlan, progress: Progress = None,
                  cancelled: Optional[Callable[[], bool]] = None) -> Dict:
    """Write the cleanup: export first, then rewrite the mod (with backups).

    ``cancelled`` is asked before each file is copied out. Cancel there stops
    before the mod is touched, takes back the copies already made, and
    returns ``{"cancelled": True}``; past the copy-out the job runs to the end.
    """
    if plan.errors:
        raise ValueError(_i18n.msg("eng.bmdb.cannot_apply", "cannot apply: {why}",
                                   why="; ".join(plan.errors)))
    mod, target = plan.mod, plan.target
    if target is None:
        raise ValueError(_i18n.msg("eng.bmdb.cannot_apply_no_export_folder", "cannot apply: no export folder"))
    say = _reporter(progress)
    tid = config.new_transfer_id()
    backup_root = config.backup_root_for(tid)
    manifest: Dict[str, List[str]] = {"backed_up": [], "created": []}

    fingerprint(mod)
    log.info("BMDB   cleanup id=%s  %s -> %s", tid, mod.name, target)
    log.info("  backups -> %s", backup_root)
    _log_cleanup_plan(plan)

    # 1) copy everything out BEFORE touching the mod, so a failure half-way
    #    leaves the mod intact rather than the assets gone and nowhere to be.
    target.mkdir(parents=True, exist_ok=True)
    n_exports = len(plan.exports)
    copied: List[Path] = []
    for i, (src, rel) in enumerate(plan.exports):
        if cancelled and cancelled():
            for dest in copied:
                try:
                    dest.unlink()
                except OSError:
                    pass
            log.info("BMDB   cleanup cancelled after %d of %d files; the mod was not touched",
                     i, n_exports)
            return {"cancelled": True, "copied": i, "of": n_exports}
        # copying is most of the wall clock, and its total is known - so this is
        # the one part of the job whose bar is a straight count of real work.
        if i % 10 == 0:
            say(2 + 68 * i / n_exports, f"copying files out - {i}/{n_exports}")
        dest = target / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dest)
        copied.append(dest)
        file_op("EXPORT", dest, f"copied out of the mod from {src}")
    say(70, "writing the export folder's modeldb")
    if plan.entry_deletes:
        (target / EXPORT_DB_NAME).write_text(
            export_modeldb_text(mod, plan.entry_deletes), encoding=modeldb.ENCODING)
    if plan.mount_deletes:
        (target / EXPORT_MOUNTS_NAME).write_text(
            removed_mounts_text(mod, plan.mount_deletes), encoding=mounts_mod.ENCODING)
    (target / README_NAME).write_text(
        _README.format(mod=mod.name, when=time.strftime("%Y-%m-%d %H:%M:%S"),
                       db=EXPORT_DB_NAME, n=len(plan.entry_deletes),
                       unused=UNUSED_SUBDIR, mounts=EXPORT_MOUNTS_NAME,
                       nm=len(plan.mount_deletes)),
        encoding="utf-8")

    # 2) now rewrite the mod, backing up every file first
    def backup_and(rel: str) -> Path:
        t = mod.data / rel
        if t.exists():
            bpath = backup_root / "data" / rel
            bpath.parent.mkdir(parents=True, exist_ok=True)
            if not bpath.exists():
                shutil.copy2(t, bpath)
            manifest["backed_up"].append(rel)
            file_op("BACKUP", t, f"-> {bpath}")
        else:
            manifest["created"].append(rel)
        return t

    def write_text(rel: str, text: str, encoding: str) -> None:
        # 92a: a mod on M2EX's text models gets descr_model_battle.txt instead
        rel, text, encoding = modeltext.redirect(mod, rel, text, encoding)
        t = backup_and(rel)
        t.parent.mkdir(parents=True, exist_ok=True)
        # descr_mount.txt is held with its own line endings, the rest with \n
        t.write_text(text, encoding=encoding,
                     newline="" if rel == "descr_mount.txt" else None)
        file_op("WRITE", t, f"{encoding}, {len(text)} chars")

    if plan.edu_text:
        say(72, "rewriting export_descr_unit.txt")
        write_text("export_descr_unit.txt", plan.edu_text, edu_mod.ENCODING)
    if plan.eop_texts:
        say(73, "rewriting the M2TWEOP unit files")
        eop.write_split(mod, plan.eop_texts, (), backup_root, manifest)
    if plan.mount_text:
        say(74, "rewriting descr_mount.txt")
        write_text("descr_mount.txt", plan.mount_text, mounts_mod.ENCODING)
    if plan.modeldb_touched:
        say(76, "rewriting battle_models.modeldb")
        write_text("unit_models/battle_models.modeldb", _modeldb_without(plan),
                   modeldb.ENCODING)
    n_deletes = len(plan.deletes)
    for i, rel in enumerate(plan.deletes):
        if i % 10 == 0:
            say(84 + 15 * i / n_deletes, f"taking files out of the mod - {i}/{n_deletes}")
        t = mod.data / rel
        if t.exists():
            # moved into the backup rather than copied there and deleted: the
            # export above already holds a copy, and a second full copy of
            # gigabytes of orphans is what made a big cleanup look stuck. A
            # rename on the same drive is instant; Undo copies it back as before.
            bpath = backup_root / "data" / rel
            try:
                bpath.parent.mkdir(parents=True, exist_ok=True)
                if bpath.exists():
                    t.unlink()
                else:
                    try:
                        config.replace(t, bpath)
                    except OSError:             # another drive: copy, then remove
                        shutil.copy2(t, bpath)
                        t.unlink()
                manifest["backed_up"].append(rel)
                manifest.setdefault("deleted", []).append(rel)
                file_op("DELETE", t, f"moved into the backup {bpath} (Undo puts it back)")
            except OSError as exc:
                plan.warnings.append(_i18n.msg("eng.bmdb.could_not_remove_data", "could not remove data/{rel}: {exc}", rel=rel, exc=exc))
                log.warning("  could not remove %s: %s", t, exc)
    say(99, "writing the log entry")

    rec = {
        "id": tid,
        "when": time.strftime("%Y-%m-%d %H:%M:%S"),
        "mode": "bmdb",
        "action": "cleanup",
        "source": mod.name,
        "source_root": str(mod.root),
        "dest": mod.name,
        "dest_root": str(mod.root),
        "unit_type": "",
        "resolved_type": ", ".join(
            [f"{n} {word}" for n, word in
             ((len(plan.entry_deletes),
               f"unused model entr{'y' if len(plan.entry_deletes) == 1 else 'ies'}"),
              (len(plan.mount_deletes),
               f"unused mount{'' if len(plan.mount_deletes) == 1 else 's'}"))
             if n]) or "nothing",
        # `entries` is written down for the recheck below: months later the export
        # folder and the backups can both be gone, and the log record is then the
        # only surviving answer to "what did that run actually take out".
        "options": {"target": str(target), "merges": [list(m) for m in plan.merges],
                    "mounts": list(plan.mount_deletes),
                    "entries": list(plan.entry_deletes)},
        "applied": True,
        "undone": False,
        "note": "",
        "summary": plan.summary(),
        "warnings": list(plan.warnings),
        "manifest": manifest,
        "backup_root": str(backup_root),
        "export_root": str(target),
    }
    config.append_log(rec)
    counted(manifest, [f"{len(plan.exports)} file(s) copied out to {target}"])
    log.info("BMDB   cleanup done id=%s", tid)
    edit._invalidate(mod)
    return rec


def _log_cleanup_plan(plan: CleanupPlan) -> None:
    """Exactly what the cleanup is about to remove, merge and move - by name.

    Written before the first file is touched, so a run that dies half-way still
    leaves a record of what it was going to do; the ``EXPORT``/``DELETE`` lines
    that follow then say how far it actually got.
    """
    log.info("  removing %d entr(y/ies), %d mount(s), %d merge(s); "
             "moving %d file(s) out, deleting %d from the mod",
             len(plan.entry_deletes), len(plan.mount_deletes), len(plan.merges),
             len(plan.exports), len(plan.deletes))
    block(f"  modeldb entries being removed ({len(plan.entry_deletes)}):",
          plan.entry_deletes or ["(none)"])
    if plan.merges:
        block(f"  entries being merged away ({len(plan.merges)}):",
              [f"{name} -> {into}  (every reference is repointed first)"
               for name, into in plan.merges])
    if plan.mount_deletes:
        block(f"  mounts being removed from descr_mount.txt ({len(plan.mount_deletes)}):",
              plan.mount_deletes)
    block(f"  files leaving the mod ({len(plan.exports)}):",
          [rel for _src, rel in plan.exports] or ["(none)"], level=logging.DEBUG)
    block(f"  files being deleted from data/ ({len(plan.deletes)}):",
          plan.deletes or ["(none)"], level=logging.DEBUG)
    if plan.kept_files:
        block(f"  files kept - still shared with an entry that stays ({len(plan.kept_files)}):",
              plan.kept_files, level=logging.DEBUG)
    if plan.warnings:
        block(f"  warnings ({len(plan.warnings)}):", plan.warnings)


def _modeldb_without(plan: CleanupPlan) -> str:
    """The mod's modeldb with the removed entries gone (header count follows)."""
    db = plan.mod.modeldb
    drop = set(plan.entry_deletes)
    original = list(db.entries)
    try:
        db.entries = [e for e in original if e.name not in drop]
        return db.to_text()
    finally:
        db.entries = original              # keep the cached parse pristine


# ---------------------------------------------------------------------------
# recheck: what a PAST cleanup took out that today's wider nets would have kept
#
# Every net above answers "may this go?" before anything moves. This section
# answers the question that only comes up afterwards, usually with the game
# already crashing: *the last cleanup ran with a narrower idea of what counts as
# a reference than the one this build has - did it take something out that today
# it would refuse to touch?*
#
# It is deliberately a separate pass rather than part of `audit`. The audit
# describes the mod as it is now; a file that is gone is not in the mod to be
# described, and the only surviving record that it ever existed is the cleanup's
# own log entry. So this reads the log, re-derives what each run removed, re-tests
# every one of those against the current (wider) nets, and then answers the
# practical question: can it be put back, and from where.


def past_cleanups(mod: Mod) -> List[dict]:
    """Applied, not-yet-undone bmdb cleanups of THIS mod, newest first.

    Matched on the destination root rather than the mod's name: two installs of
    the same overhaul sit in folders with the same name often enough, and putting
    another install's files back into this one would be a worse bug than the one
    this whole section exists to fix.
    """
    try:
        root = mod.root.resolve()
    except OSError:
        root = mod.root
    out = []
    for rec in config.load_log():
        if rec.get("mode") != "bmdb" or rec.get("action") != "cleanup":
            continue
        if not rec.get("applied") or rec.get("undone"):
            continue
        try:
            if Path(rec.get("dest_root", "")).resolve() != root:
                continue
        except OSError:
            continue
        out.append(rec)
    out.sort(key=lambda r: r.get("when", ""), reverse=True)
    return out


def removed_entries(rec: dict) -> List[str]:
    """The entry names a cleanup dropped from the modeldb.

    Three sources, in order of how much they can be trusted, because a run from
    an older build did not write the names down:

      1. the log record itself (every run from this build onwards);
      2. ``removed_battle_models.modeldb`` in the export folder - the standalone
         database the cleanup wrote of exactly those entries;
      3. the backed-up modeldb minus the live one. Last resort: it is a diff, so
         anything edited since shows up in it too.
    """
    named = [str(x).lower() for x in ((rec.get("options") or {}).get("entries") or [])]
    if named:
        return named
    export = Path(rec.get("export_root") or "|") / EXPORT_DB_NAME
    if export.is_file():
        try:
            return [e.name for e in modeldb.parse_file(export).entries]
        except Exception as exc:
            log.info("BMDB   recheck: %s not parsed: %s", export, exc)
    db_rel = Path("data") / "unit_models" / "battle_models.modeldb"
    backup = Path(rec.get("backup_root") or "|") / db_rel
    live = Path(rec.get("dest_root") or "|") / db_rel
    if backup.is_file() and live.is_file():
        try:
            was = {e.name for e in modeldb.parse_file(backup).entries}
            now = {e.name for e in modeldb.parse_file(live).entries}
            return sorted(was - now)
        except Exception as exc:
            caught("BMDB   recheck: could not diff %s: %s", backup, exc)
    return []


def _revert_source(rec: dict, rel: str) -> Tuple[str, Optional[Path]]:
    """``("backup"|"export"|"", path)`` - where ``data/<rel>`` can be copied from.

    The export folder holds a removed entry's own files under ``data/`` and the
    files no entry mentioned under ``unused_files/data/``, so both are tried:
    which of the two a given file went into depends on why it was removed, and
    nothing asking this question should have to care.
    """
    backup = Path(rec.get("backup_root") or "|") / "data" / rel
    if backup.is_file():
        return "backup", backup
    export_root = Path(rec.get("export_root") or "|")
    for candidate in (export_root / "data" / rel,
                      export_root / UNUSED_SUBDIR / "data" / rel):
        if candidate.is_file():
            return "export", candidate
    return "", None


def _revert_source_entry(rec: dict) -> Tuple[str, Optional[Path]]:
    """Where a removed *entry* can be read back from - a modeldb, not a file."""
    backup = (Path(rec.get("backup_root") or "|") / "data" / "unit_models"
              / "battle_models.modeldb")
    if backup.is_file():
        return "backup", backup
    export = Path(rec.get("export_root") or "|") / EXPORT_DB_NAME
    if export.is_file():
        return "export", export
    return "", None


# A filename ending in one of the extensions a battle model's files actually
# have. Matched over the whole file in one pass rather than by tokenising line by
# line: a mod ships text files with millions of lines and half of them mention a
# `.texture` somewhere, so a per-line tokeniser spends all its time on words that
# could never be a filename. Path separators are outside the class on purpose, so
# `data/unit_models/x/y.mesh` yields `y.mesh` - the part the index is keyed by.
_UM_FILE_RE = re.compile(r"[a-z0-9_.\-]+\.(?:mesh|texture|cas|spr|tga|dds)",
                         re.IGNORECASE)
# How much of a file is sniffed for a NUL byte before deciding it is binary. A
# text file in a mod has none anywhere; a binary container has one almost at once.
_SNIFF = 8192


def unit_model_refs(mod: Mod, also: Sequence[str] = (),
                    report: Optional[Callable[[float, str], None]] = None
                    ) -> Dict[str, str]:
    """``data-relative unit_models file -> "<file>:<line>"`` for every text mention.

    The one net the rest of this module does not cast: a file under
    ``data/unit_models`` named by a text file *as a file* - written as a path
    (``data/unit_models/foo/bar.mesh``) or as a bare filename (``bar.mesh``) in a
    campaign script, a Lua script, or any ``.txt`` the mod ships. Nothing in the
    modeldb has to know about such a file for the game to need it, so nothing in
    the orphan sweep would ever see it.

    A bare filename must carry its extension to count. A mesh called
    ``rohan_rider.mesh`` shares its stem with half the ``rohan_rider`` names in a
    mod, and matching on the stem turns every one of those into a false "still
    used" that pins real dead weight in place forever - the one direction this
    module is otherwise happy to be wrong in, but not at that hit rate.

    ``also`` is data-relative paths to look for that are NOT on disk. The recheck
    passes the files past cleanups removed, and it has to: a file that is gone is
    the only kind this scan is ever asked about, and an index built from the tree
    alone could never contain it.
    """
    base = mod.unit_models_dir
    by_name: Dict[str, List[str]] = {}
    if base.is_dir():
        for rel, name, _size in _walk_files(base, base.relative_to(mod.data).as_posix()):
            if ".modeldb" not in name.lower():
                by_name.setdefault(name.lower(), []).append(rel.lower())
    for rel in also:
        key = _norm(rel)
        name = key.rsplit("/", 1)[-1]
        if key not in by_name.setdefault(name, []):
            by_name[name].append(key)
    if not by_name:
        return {}

    out: Dict[str, str] = {}
    files = mod.scanned_files["text"]     # the same walk the rest of the audit uses
    total = len(files) or 1
    skipped = 0
    for i, p in enumerate(files):
        if report and i % 25 == 0:
            report(i / total, p.name)
        where = campaign_label(mod, p)
        try:
            with p.open("rb") as raw:
                if b"\x00" in raw.read(_SNIFF):
                    skipped += 1       # a binary that happens to wear a text suffix
                    continue
            # Read a line at a time, never the whole file: a mod ships text files
            # of a few hundred megabytes, and holding one of those AND the
            # lower-cased copy of it is how this scan used to run the server out
            # of memory. Streaming also hands out the line number for free.
            with p.open("r", encoding="latin-1", errors="replace") as fh:
                for n, line in enumerate(fh, 1):
                    for m in _UM_FILE_RE.finditer(line):
                        for rel in by_name.get(m.group(0).lower(), ()):
                            out.setdefault(rel, f"{where}:{n}")
        except OSError:
            continue
    if skipped:
        log.info("BMDB   text scan skipped %d binary file(s) wearing a text suffix",
                 skipped)
    if report:
        report(1.0, "")
    return out


def recheck(mod: Mod, progress: Progress = None) -> dict:
    """Everything a past cleanup removed that today's nets say it should not have.

    One row per removed thing, carrying the three facts a decision needs: what was
    removed, why this build now thinks it was needed, and whether a copy still
    exists to put it back from. Anything already back on disk is dropped from the
    report - it is not a problem any more, however it got fixed.
    """
    say = _reporter(progress)
    say(2, "reading the cleanup log")
    runs = past_cleanups(mod)
    if not runs:
        say(100, "done")
        return {"mod": mod.name, "root": str(mod.root), "runs": [], "rows": [],
                "checked_files": 0, "checked_entries": 0, "revertable": 0,
                "nets": _net_summary(mod, {})}

    say(16, "reading units, mounts, characters and campaign scripts")
    users = entry_users(mod)
    say(24, "reading data/descr_*.txt and the mod's .lua scripts")
    mentions = name_mentions(
        mod, lambda frac, where: say(24 + 16 * frac,
                                     f"reading .lua scripts{' - ' + where if where else ''}"))
    say(40, "reading every text file for a unit_models filename")
    # The files those runs removed are handed to the scan by name: they are not on
    # disk to be indexed, and they are the only files this whole pass is about.
    gone = [str(r) for rec in runs
            for r in ((rec.get("manifest") or {}).get("deleted") or [])]
    text_refs = unit_model_refs(
        mod, gone,
        lambda frac, where: say(40 + 45 * frac,
                                f"reading text files{' - ' + where if where else ''}"))
    say(86, "checking what past cleanups removed")

    live_files = set()
    for e in mod.modeldb.entries:
        live_files.update(_norm(f) for f in _used_files(e))
    have_entries = {e.name for e in mod.modeldb.entries}

    rows: List[dict] = []
    run_rows: List[dict] = []
    n_files = n_entries = 0
    for rec in runs:
        rid, when = rec.get("id", ""), rec.get("when", "")
        removed_f = [str(r).replace("\\", "/") for r in
                     ((rec.get("manifest") or {}).get("deleted") or [])]
        removed_e = removed_entries(rec)
        n_files += len(removed_f)
        n_entries += len(removed_e)
        hits = 0

        for rel in removed_f:
            if (mod.data / rel).is_file():
                continue                       # already back: nothing to report
            key = _norm(rel)
            why = []
            if key in live_files:
                why.append(_i18n.msg("eng.bmdb.named_by_an_entry_still_in", "named by an entry still in the live modeldb"))
            if key in text_refs:
                why.append(_i18n.msg("eng.bmdb.named_by", "named by {text_refs}", text_refs=text_refs[key]))
            if not why:
                continue
            source, path = _revert_source(rec, rel)
            hits += 1
            rows.append({"kind": "file", "run": rid, "when": when, "name": rel,
                         "why": why, "source": source,
                         "from": str(path) if path else "", "revertable": bool(source)})

        for name in removed_e:
            if name in have_entries:
                continue                       # already put back
            why = []
            described = describe_users(users, name)
            if described:
                why.append(_i18n.msg("eng.bmdb.still_referenced_as", "still referenced as {described}",
                                     described=described))
            row = mentions.get(name)
            if row:
                why.append(_i18n.msg("eng.bmdb.named_by_2", "named by {file}", file=row['file']))
            if not why:
                continue
            source, path = _revert_source_entry(rec)
            hits += 1
            rows.append({"kind": "entry", "run": rid, "when": when, "name": name,
                         "why": why, "source": source,
                         "from": str(path) if path else "", "revertable": bool(source)})

        run_rows.append({
            "id": rid, "when": when, "summary": rec.get("summary", ""),
            "files": len(removed_f), "entries": len(removed_e), "hits": hits,
            "missing": sum(1 for r in removed_f if not (mod.data / r).is_file()),
            "backup": str(rec.get("backup_root") or ""),
            "backup_here": Path(rec.get("backup_root") or "|").is_dir(),
            "export": str(rec.get("export_root") or ""),
            "export_here": Path(rec.get("export_root") or "|").is_dir(),
        })

    say(100, "done")
    out = {
        "mod": mod.name, "root": str(mod.root),
        "runs": run_rows, "rows": rows,
        "checked_files": n_files, "checked_entries": n_entries,
        "revertable": sum(1 for r in rows if r["revertable"]),
        "nets": _net_summary(mod, text_refs),
    }
    _log_recheck(mod, out)
    return out


def _net_summary(mod: Mod, text_refs: Dict[str, str]) -> dict:
    """What the recheck read, for the dialog's "here is what I looked at" line."""
    return {
        "campaign_files": [campaign_label(mod, p) for p in campaign_files(mod)],
        "text_refs": len(text_refs),
        "lua_files": len(mod.lua_files),
    }


def _log_recheck(mod: Mod, out: dict) -> None:
    """The whole finding, by name - this is a report about a mod that broke."""
    log.info("BMDB   recheck of %s - %d past cleanup(s), %d file(s) and %d entr(y/ies) "
             "removed in total, %d now look wrong (%d can be put back)",
             mod.name, len(out["runs"]), out["checked_files"], out["checked_entries"],
             len(out["rows"]), out["revertable"])
    for r in out["runs"]:
        log.info("  %s  %s - %d file(s) / %d entr(y/ies) removed, %d still missing, "
                 "%d flagged; backup %s, export %s", r["id"], r["when"], r["files"],
                 r["entries"], r["missing"], r["hits"],
                 "present" if r["backup_here"] else "GONE",
                 "present" if r["export_here"] else "GONE")
    block(f"  should not have been removed ({len(out['rows'])}):",
          [f"{r['kind']} {r['name']}  <- {'; '.join(r['why'])}"
           f"  [{'revert from the ' + r['source'] if r['revertable'] else 'NO COPY LEFT'}]"
           for r in out["rows"]] or ["(none)"])


# ---------------------------------------------------------------------------
# recheck: putting it back


def revert_recheck(mod: Mod, picks: Sequence[dict], progress: Progress = None) -> dict:
    """Copy the picked rows back into the mod, and say what could not be.

    Files are copied from whichever surviving source :func:`_revert_source` found;
    entries are read back out of the modeldb they were saved into and appended to
    the live one. The write goes through the same backup-and-log machinery every
    other write in this module uses, so a revert that turns out to be wrong is
    itself undoable from 🕑 Log.
    """
    say = _reporter(progress)
    runs = {r.get("id"): r for r in past_cleanups(mod)}
    files = [p for p in picks if p.get("kind") == "file"]
    entries = [p for p in picks if p.get("kind") == "entry"]

    tid = config.new_transfer_id()
    backup_root = config.backup_root_for(tid)
    manifest: Dict[str, List[str]] = {"backed_up": [], "created": []}
    restored: List[str] = []
    failed: List[str] = []

    log.info("BMDB   recheck revert id=%s  %s - %d file(s), %d entr(y/ies)",
             tid, mod.name, len(files), len(entries))

    total = len(files) or 1
    for i, pick in enumerate(files):
        if i % 10 == 0:
            say(4 + 70 * i / total, f"putting files back - {i}/{len(files)}")
        rel = str(pick.get("name") or "").replace("\\", "/")
        rec = runs.get(pick.get("run"))
        if rec is None:
            failed.append(f"data/{rel}: its cleanup is no longer in the log")
            continue
        _source, src = _revert_source(rec, rel)
        if src is None:
            failed.append(f"data/{rel}: no copy left in the backup or the export folder")
            continue
        dest = mod.data / rel
        try:
            dest.parent.mkdir(parents=True, exist_ok=True)
            if dest.exists():                  # somebody put it back already
                restored.append(rel)
                continue
            shutil.copy2(src, dest)
        except OSError as exc:
            failed.append(f"data/{rel}: {exc}")
            continue
        manifest["created"].append(rel)        # Undo takes it away again
        restored.append(rel)
        file_op("RESTORE", dest, f"put back from {src}")

    if entries:
        say(78, "putting entries back into battle_models.modeldb")
        added, missed = _restore_entries(mod, entries, runs, backup_root, manifest)
        restored += [f"entry {n}" for n in added]
        failed += missed

    say(96, "writing the log entry")
    rec = {
        "id": tid,
        "when": time.strftime("%Y-%m-%d %H:%M:%S"),
        "mode": "bmdb",
        "action": "recheck_revert",
        "source": mod.name,
        "source_root": str(mod.root),
        "dest": mod.name,
        "dest_root": str(mod.root),
        "unit_type": "",
        "resolved_type": f"{len(restored)} item(s) put back",
        "options": {"picks": [dict(p) for p in picks]},
        "applied": True,
        "undone": False,
        "note": "",
        "summary": (_i18n.msg("eng.bmdb.put_things_back_some_failed",
                              "put {restored} thing(s) back into {mod} that a past "
                              "cleanup removed\n  ! {failed} could not be restored",
                              restored=len(restored), mod=mod.name, failed=len(failed))
                    if failed else
                    _i18n.msg("eng.bmdb.put_things_back",
                              "put {restored} thing(s) back into {mod} that a past "
                              "cleanup removed", restored=len(restored), mod=mod.name)),
        "warnings": list(failed),
        "manifest": manifest,
        "backup_root": str(backup_root),
    }
    config.append_log(rec)
    counted(manifest, [f"{len(restored)} item(s) put back, {len(failed)} could not be"])
    block(f"  put back ({len(restored)}):", restored or ["(none)"])
    if failed:
        block(f"  could NOT be put back ({len(failed)}):", failed)
    say(100, "done")
    edit._invalidate(mod)
    mod.drop_caches()
    return {"id": tid, "restored": restored, "failed": failed, "record": rec}


def _restore_entries(mod: Mod, picks: Sequence[dict], runs: Dict[str, dict],
                     backup_root: Path, manifest: Dict[str, List[str]]
                     ) -> Tuple[List[str], List[str]]:
    """Append the picked entries back into the live modeldb, from their saved copy.

    Appended rather than put back where they were: nothing reads a modeldb by
    position, and rebuilding the original order would mean trusting a file the
    mod has been edited past. The header count is rewritten by
    :meth:`modeldb.ModelDb.to_text`, so appending is a complete answer.
    """
    added: List[str] = []
    missed: List[str] = []
    wanted: Dict[str, List[str]] = {}
    for p in picks:
        wanted.setdefault(str(p.get("run") or ""), []).append(
            str(p.get("name") or "").lower())

    db = mod.modeldb
    have = {e.name for e in db.entries}
    found: List["modeldb.ModelEntry"] = []
    for run_id, names in wanted.items():
        rec = runs.get(run_id)
        if rec is None:
            missed += [f"entry {n}: its cleanup is no longer in the log" for n in names]
            continue
        _source, path = _revert_source_entry(rec)
        if path is None:
            missed += [f"entry {n}: no copy left in the backup or the export folder"
                       for n in names]
            continue
        try:
            saved = modeldb.parse_file(path).by_name()
        except Exception as exc:
            missed += [f"entry {n}: {path} could not be read ({exc})" for n in names]
            continue
        for n in names:
            if n in have:
                added.append(n)                # already back
                continue
            entry = saved.get(n)
            if entry is None:
                missed.append(f"entry {n}: not in {path}")
                continue
            found.append(entry)
            have.add(n)
            added.append(n)

    if not found:
        return added, missed

    original = list(db.entries)
    try:
        db.entries = original + found
        text = db.to_text()
    finally:
        db.entries = original
    # 92a: a mod on M2EX's text models gets descr_model_battle.txt instead
    rel, text, _enc = modeltext.redirect(mod, "unit_models/battle_models.modeldb", text, modeldb.ENCODING)
    target = mod.data / rel
    bpath = backup_root / "data" / rel
    bpath.parent.mkdir(parents=True, exist_ok=True)
    if target.exists() and not bpath.exists():
        shutil.copy2(target, bpath)
        manifest["backed_up"].append(rel)
        file_op("BACKUP", target, f"-> {bpath}")
    target.write_text(text, encoding=_enc)
    file_op("WRITE", target, f"{len(found)} entr(y/ies) put back")
    return added, missed
