"""Armory targets that are not an EDU unit: character models and mounts.

The models a faction's generals, captains, leader and heir wear in battle are
not named in export_descr_unit.txt, and neither are the horses, camels,
elephants and beasts units ride. This module lists them for the Armory's
import dialog and plans the two install targets that write them:

* ``faction_character_target`` ``{faction, kind}``: ``kind`` ``general`` is the
  ``battle_model`` of the faction's ``named character`` block in
  descr_character.txt (every general without a model of his own), ``captain``
  the one of its ``general`` block. A block can list several factions; the
  line then changes for all of them, and the plan says so.
* ``mount_target`` ``{mount, action, new_name}``: ``repoint`` makes the
  descr_mount.txt block ``mount`` use the new entry; ``new`` copies that block
  as a new mount ``new_name`` that uses it, leaving the original alone.

Named characters of a campaign (leader, heir, a named general) are
``armunit.character_targets`` / ``_character_plan``; this module only lists
them alongside, with the model each one wears now.
"""
from __future__ import annotations

import shutil
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional

from . import campstrat, characters, config, stratchar
from . import keyblock as kb
from . import i18n as _i18n
from . import mounts as mounts_mod
from .logutil import file_op, log

# descr_character.txt section -> the kind the Armory calls it
_SECTIONS = {"named character": "general", "general": "captain"}
MOUNT_REL = "descr_mount.txt"


def character_rows(mod) -> List[dict]:
    """Every battle model a character wears, by faction and kind.

    ``kind`` general / captain come from descr_character.txt (``line`` is the
    1-based battle_model line, ``shared`` the other factions of its block);
    leader / heir / named from each campaign's descr_strat.txt, where a named
    character can carry a ``battle_model`` of his own.
    """
    out: List[dict] = []
    try:
        doc = characters.parse(characters._read(mod))
    except Exception:
        doc = None
    for sec in (doc.sections if doc else []):
        kind = _SECTIONS.get(sec.name.lower())
        if not kind:
            continue
        for block in sec.blocks:
            row = next((r for r in block.rows if r.key == "battle_model"), None)
            if row is None or not row.value:
                continue
            for fac in block.factions:
                out.append({"faction": fac, "kind": kind, "who": "", "campaign": "",
                            "entry": row.value.lower(), "line": row.line + 1,
                            "shared": [f for f in block.factions if f != fac]})
    try:
        campaigns = campstrat.campaigns(mod)
    except Exception:
        campaigns = []
    for campaign in campaigns:
        try:
            sf = campstrat.read_strat(mod, campaign)
        except Exception:
            continue
        for faction in sf.of_kind("faction"):
            for n in stratchar.characters_of(sf, faction):
                model = str(n.get("battle_model") or "").strip()
                if n.get("type") != "named character" or not model:
                    continue
                rank = str(n.get("rank") or "")
                out.append({"faction": faction.name, "kind": rank if rank in ("leader", "heir") else "named",
                            "who": n.name, "campaign": campaign, "entry": model.lower(),
                            "line": n.start + 1, "shared": []})
    return out


def mount_rows(mod) -> List[dict]:
    """descr_mount.txt as the Armory lists it: each mount and its model."""
    return [{"mount": m.type, "class": m.mount_class, "entry": m.model.lower()}
            for m in mod.mount_file.mounts if m.type]


def faction_character_targets(mod) -> List[dict]:
    """The descr_character rows an install can repoint, one per faction and kind."""
    return [r for r in character_rows(mod) if r["kind"] in ("general", "captain")]


# ---------------------------------------------------------------------------
# install: a faction's general or captain


def plan_faction_character(mod, target: dict, entry: str) -> "characters.CharPlan":
    """descr_character.txt with the chosen block's battle_model set to ``entry``."""
    faction, kind = str(target.get("faction") or ""), str(target.get("kind") or "")
    rows = [r for r in faction_character_targets(mod)
            if r["faction"].lower() == faction.lower() and r["kind"] == kind]
    if not rows or not entry:
        p = characters.CharPlan(mod=mod)
        p.errors.append(_i18n.msg("eng.armtargets.no_character_line",
                                  "{faction} has no {kind} battle_model line in descr_character.txt",
                                  faction=faction, kind=kind))
        return p
    row = rows[0]
    text = characters._read(mod)
    p = characters.plan(mod, {"values": {str(row["line"]): entry}, "sig": characters._sig(text)})
    # 2026-12-14: they wear it already - a line to say so, not a refusal that
    # stopped the whole install writing anything (report R-20261212-DB9491)
    same = _i18n.msg("eng.characters.nothing_to_change", "nothing to change")
    if p.errors == [same] and not p.text:
        p.errors = []
        p.changes.append(_i18n.msg("eng.armtargets.already_wear", "{faction}'s {kind} already wear {entry}; descr_character.txt is left as it is",
                                   faction=faction, kind=kind, entry=entry))
    if row["shared"]:
        p.warnings.append(_i18n.msg("eng.armtargets.shared_block",
                                    "the line is shared: {factions} change with it",
                                    factions=", ".join(row["shared"])))
    return p


# ---------------------------------------------------------------------------
# install: a mount


@dataclass
class MountPlan:
    mod: object = None
    text: str = ""
    changes: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    errors: List[str] = field(default_factory=list)

    def summary(self) -> str:
        return "\n".join([MOUNT_REL] + ["  " + c for c in self.changes])

    def payload(self) -> Dict:
        return {"files": [MOUNT_REL] if self.text else [], "changes": list(self.changes),
                "warnings": list(self.warnings), "errors": list(self.errors),
                "ok": not self.errors and bool(self.text)}


def plan_mount(mod, target: dict, entry: str) -> MountPlan:
    """descr_mount.txt with ``target['mount']`` repointed, or copied as a new mount."""
    p = MountPlan(mod=mod)
    mf = mod.mount_file
    src = mf.get(str(target.get("mount") or ""))
    action = target.get("action") or "repoint"
    if src is None:
        p.errors.append(_i18n.msg("eng.armtargets.no_mount", "{mod} has no mount {mount}",
                                  mod=mod.name, mount=target.get("mount") or ""))
        return p
    if not entry:
        p.errors.append(_i18n.msg("eng.armtargets.no_entry", "name the model entry first"))
        return p
    if not src.model:
        p.errors.append(_i18n.msg("eng.armtargets.mount_no_model",
                                  "{mount} names no model to replace", mount=src.type))
        return p
    old = src.model
    if action == "new":
        name = " ".join(str(target.get("new_name") or "").split())
        if not name:
            p.errors.append(_i18n.msg("eng.armtargets.new_mount_name", "give the new mount a name"))
            return p
        if mf.get(name) is not None:
            p.errors.append(_i18n.msg("eng.armtargets.mount_taken", "{mod} already has a mount {mount}",
                                      mod=mod.name, mount=name))
            return p
        raw = mounts_mod.rewrite_mount_raw(src.raw, type_new=name, model_map={old: entry})
        body = mf.to_text()
        if body and not body.endswith("\n"):
            body += "\r\n" if "\r\n" in body else "\n"
        p.text = body + raw
        p.changes.append(_i18n.msg("eng.armtargets.mount_new", "new mount {new}, a copy of {mount}, rides {entry}",
                                   new=name, mount=src.type, entry=entry))
        return p
    users = [u.type for u in mod.edu.units if (u.mount or "").lower() == src.type.lower()]
    # spliced, not edited in place: the parsed file is cached on the mod
    p.text = mf.preamble + "".join(
        mounts_mod.rewrite_mount_raw(m.raw, model_map={old: entry}) if m is src else m.raw
        for m in mf.mounts)
    p.changes.append(_i18n.msg("eng.armtargets.mount_repoint", "{mount}: model {old} -> {entry}",
                               mount=src.type, old=old, entry=entry))
    if users:
        p.warnings.append(_i18n.msg("eng.armtargets.mount_users", "{n} unit(s) ride it: {units}",
                                    n=len(users), units=", ".join(users[:8]) + (" ..." if len(users) > 8 else "")))
    return p


def apply_mount(p: MountPlan) -> Dict:
    """Write descr_mount.txt (backed up first, so Undo restores it)."""
    if p.errors or not p.text:
        raise ValueError("; ".join(p.errors) or "nothing to change")
    mod = p.mod
    tid = config.new_transfer_id()
    backup_root = config.backup_root_for(tid)
    target = Path(mod.data) / MOUNT_REL
    manifest = {"backed_up": [], "created": []}
    if target.is_file():
        bpath = backup_root / "data" / MOUNT_REL
        bpath.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(target, bpath)
        file_op("BACKUP", target, f"-> {bpath}")
        manifest["backed_up"].append(MOUNT_REL)
    else:
        manifest["created"].append(MOUNT_REL)
    kb.write_text(target, p.text, mounts_mod.ENCODING)
    file_op("WRITE", target, f"{len(p.text)} chars")
    rec = {
        "id": tid, "when": time.strftime("%Y-%m-%d %H:%M:%S"),
        "mode": "mounts", "action": "edit",
        "source": mod.name, "source_root": str(mod.root),
        "dest": mod.name, "dest_root": str(mod.root),
        "unit_type": MOUNT_REL, "resolved_type": MOUNT_REL,
        "options": {}, "applied": True, "undone": False, "note": "",
        "summary": "\n".join(p.changes), "warnings": list(p.warnings),
        "manifest": manifest, "backup_root": str(backup_root),
    }
    config.append_log(rec)
    log.info("MOUNTS %s in %s, id=%s", "; ".join(p.changes), mod.name, tid)
    return {"id": tid, "record": rec}
