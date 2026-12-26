"""Unit *editing* engine - the second mode of the tool (Stage 13).

Where :mod:`unittransfer.transfer` moves a unit from one mod into another, this
module changes a unit **inside a single mod**:

  * edit any EDU field of an existing unit (including deleting a field outright -
    blanking a value is not the same thing to the game);
  * rename its ``type`` / ``dictionary`` (the dictionary rename carries the
    localisation record and the unit-card files with it, otherwise the unit
    silently loses its name and icons);
  * edit its localised name / description / short description;
  * edit the battle_models.modeldb entries it uses - every mesh / texture /
    normal-map / sprite path, and the entry name (EDU refs follow the rename);
  * create a NEW modeldb entry cloned from one the unit already uses: you point
    at a mesh and a texture on disk and say which folder inside ``data/`` they
    should land in, and the files are copied there and the entry rewritten to
    reference them. Sprites, the faction (ownership) texture records and the
    footer - animations/skeletons and the torch block - come from the cloned
    entry, so the new model stays valid;
  * delete a unit, optionally taking its localisation record, its now-unused
    modeldb entries and its icons with it.

Creating a *new unit from an existing one* is not implemented here: that is
exactly a transfer whose source and destination are the same mod, so the UI
reuses :func:`unittransfer.transfer.plan_transfer` for it and gets dedup,
conflict resolution, the base-unit templating and the field editor for free.

Every write goes through the same backup + log record as a transfer, so the
existing Undo / "Revert to here" buttons work on edits too.
"""
from __future__ import annotations

import hashlib
import re
import shutil
import time
from dataclasses import dataclass, field, replace as _dc_replace
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from . import config
from . import edu as edu_mod
from . import educeil, eop, localization, modeldb, modflags, mounts, unitrefs
from .logutil import counted, file_op, fingerprint, log, stamp_written
from .mod import Mod
# where a unit falls back to when card_pic_dir / info_pic_dir isn't pinned; shared
# with the transfer engine so both put mercenary icons in the same place
from .transfer import MERC_CARD_DIR, MERC_INFO_DIR
from . import i18n as _i18n
from . import keyblock as kb, modeltext, rome

# ---------------------------------------------------------------------------
# request objects (built from the JSON body by ``from_dict``)


# A unit block *is* its `type` line (that's where parsing starts), the game finds
# its name/icons through `dictionary`, and it needs a body model - removing any of
# these doesn't edit the unit, it corrupts the file.
PROTECTED_FIELDS = {"type", "dictionary", "soldier", "soldiers"}

# In a modeldb with no leading `blank` sentinel the FIRST entry carries the extra
# reserved int-pairs the game expects there (see modeldb._read_entry's ``pad``).
# Deleting it would leave an unpadded entry in that position and the file would no
# longer parse, so it is always kept.
def pad_entry_kept(name: str):
    return _i18n.msg(
        "eng.edit.padded_first_entry_kept",
        "'{name}' is the modeldb's padded first entry - removing it would "
        "corrupt the file (this mod has no 'blank' sentinel entry), so it "
        "is kept.", name=name)


@dataclass
class ModelEdit:
    """Changes to an existing modeldb entry.

    ``paths`` addresses individual slots by span index (that's how meshes are
    edited). Textures go through ``defaults`` / ``faction_paths`` instead, keyed
    by faction + kind, because ticking a faction on or off in ``factions``
    renumbers every texture span - an index captured by the browser before that
    would land on the wrong slot.
    """
    entry: str                                   # entry name as it is today
    new_name: str = ""                           # rename (EDU refs follow)
    # The entry as the user hand-edited it in Code View. Empty means "use what's
    # in the modeldb"; when set it REPLACES the entry's text, and everything
    # below still applies on top of it.
    raw_entry: str = ""
    paths: Dict[int, str] = field(default_factory=dict)   # span index -> new path
    copies: List[dict] = field(default_factory=list)      # [{"i", "src"}] files to bring in
    # files copied into the mod without owning a slot - a texture imported for
    # the default/per-faction boxes is named by ``defaults``/``faction_paths``,
    # not by span index, so the copy has to be requested separately
    imports: List[dict] = field(default_factory=list)     # [{"src", "dest_dir"}]
    # texture kinds: texture | normal | sprite | attach_texture | attach_normal
    defaults: Dict[str, str] = field(default_factory=dict)          # applied to every faction
    faction_paths: Dict[str, Dict[str, str]] = field(default_factory=dict)  # per-faction override
    factions: Optional[List[str]] = None         # None = leave the records alone
    move_dir: str = ""                           # relocate mesh/textures under data/<move_dir>
    move_shared: bool = False                    # repoint other entries using those files too
    # 98e: copy every texture outside <model folder>/textures into it and point
    # the entry there (see :func:`_plan_gather`)
    gather: bool = False
    # The entry's animation records, by position: [{"mount_type", "primary",
    # "secondary"}]. None = leave them alone. Only those three names change;
    # the record count and the weapon skeletons stay as they are
    # (:func:`modeldb.rewrite_animations`).
    animations: Optional[List[Dict[str, str]]] = None


@dataclass
class NewModel:
    """A new modeldb entry cloned from an existing one."""
    name: str
    clone_from: str
    dest_dir: str = ""                # folder under data/ the files are copied to
    mesh_src: str = ""                # absolute path of the .mesh to import
    mesh_all_lods: bool = True        # point every LOD at it (else only LOD 0)
    texture_src: str = ""             # absolute path of the .texture to import
    normal_src: str = ""
    sprite_src: str = ""              # blank -> keep the clone's sprites
    # An attachment (the horse a rider sits on, a shield sheet) is a second
    # texture group with its own files, so it gets its own two slots. Blank ->
    # keep the clone's, unless `apply_to_attach` points them at the main texture.
    attach_texture_src: str = ""
    attach_normal_src: str = ""
    apply_to_attach: bool = False     # also repoint the attachment textures
    assign_to: str = ""               # EDU slot to point at the new entry
    # An entry written out whole, a Blender export's ``<name>_bmdb.txt``, in
    # place of a clone: its text as it stands (renamed to ``name`` if that
    # differs), and the files it names, each copied from disk to exactly the
    # path the entry gives it (``{rel under data/: absolute source}``).
    raw_entry: str = ""
    files: Dict[str, str] = field(default_factory=dict)
    replace: bool = False             # put it in place of the mod's entry of that name
    # the clone's animation skeletons renamed, {old lower: new}: a scaled kit
    # of each (Armory's body scale) played in their place
    skeletons: Dict[str, str] = field(default_factory=dict)
    # 2026-12-08: a sheet of its own for some factions, {faction lower:
    # {texture_src, normal_src, attach_texture_src, attach_normal_src}}. Those
    # factions' records point at these; every other faction at the slots above.
    faction_textures: Dict[str, Dict[str, str]] = field(default_factory=dict)
    # 2026-12-23: folders of their own for the main and the attachment sheets,
    # taken as they are; "" is <dest_dir>/textures
    texture_dir: str = ""
    attach_dir: str = ""
    # {absolute source: the file name its copy gets}; a source not here keeps its own
    rename: Dict[str, str] = field(default_factory=dict)


@dataclass
class DeleteOptions:
    remove_loc: bool = True
    remove_models: bool = True        # only entries no other unit/mount uses,
                                      # and the unit's mount when nothing else rides it
    remove_assets: bool = False       # mesh/texture files of those entries
    remove_icons: bool = False
    # the lines elsewhere that only name the unit: recruitment, armies and
    # garrisons, mercenary pools, rebel lists (unitrefs.remove_refs)
    remove_refs: bool = True
    # One faction only: the unit stays, that faction leaves its ownership and
    # era lines and the recruitment and armies that are its own
    # (unitrefs.remove_for_faction). "" deletes the unit for every faction.
    faction: str = ""


@dataclass
class EditRequest:
    unit: str
    new_type: str = ""
    new_dictionary: str = ""
    # The unit's EDU block as the user hand-edited it in Code View. Empty means
    # "use what's on disk", which is every request that never opened the text
    # pane. When it is set it REPLACES the block wholesale - line order, spacing
    # and comments included - and `field_overrides` then apply on top of it, so a
    # box edited after a text edit still lands.
    raw_block: str = ""
    field_overrides: Dict[str, str] = field(default_factory=dict)
    remove_fields: List[str] = field(default_factory=list)
    # M2EX: the models the men are picked from, `{"skeleton": entry, "tiers":
    # [{"level": n, "models": [entry]}]}`, written as a `soldiers` block; tiers
    # None goes back to a soldier line. None: leave the men as they are.
    soldiers: Optional[dict] = None
    # The tool's own tier metadata (:data:`unittransfer.edu.MARKER`), which is a
    # comment line and so cannot ride in `field_overrides` - `block_fields`
    # skips comments, by design. ``None`` means "leave it alone"; ``""`` clears
    # it, which is not the same thing and has to be tellable apart.
    tier: Optional[str] = None
    tier_variant: Optional[str] = None
    loc: Optional[dict] = None                   # {name, descr, descr_short}
    model_edits: List[ModelEdit] = field(default_factory=list)
    new_models: List[NewModel] = field(default_factory=list)
    # Replacement card / info card imported from anywhere on disk, or named by
    # its path under the mod's own data/. Copied into every owning faction's
    # folder under the dictionary-derived name - see :func:`_plan_icon_import`.
    card_src: str = ""
    info_src: str = ""
    # Which folders that copy actually reaches. Empty means every owning faction
    # plus the merc fallback, which is what one picture for the whole unit means.
    # A subset is a deliberate "these factions and not the others": a mod that
    # ships different art per faction is not always wrong to.
    card_folders: List[str] = field(default_factory=list)
    info_folders: List[str] = field(default_factory=list)
    # 2026-11-24: the card maker's "only these folders": the unit's picture is
    # taken out of every other folder it is in, so those factions fall back
    # (with mercs alone picked, one card for every faction)
    card_only: bool = False
    info_only: bool = False
    remove_old_icons: bool = False               # after a dictionary rename
    delete: bool = False
    delete_options: DeleteOptions = field(default_factory=DeleteOptions)


# Texture slots a faction record exposes to the editor. The attachment *sprite*
# is deliberately absent: it is the bare "0" meaning "no sprite" in all but a
# handful of entries across every mod tested, and a field that is empty on
# essentially every unit is one more thing to break by accident. The rare entry
# that does carry one keeps it - a save rewrites the spans it was handed and
# leaves every other byte of the entry alone.
TEXTURE_KINDS = {("main", "texture"): "texture",
                 ("main", "normal"): "normal",
                 ("main", "sprite"): "sprite",
                 ("attach", "texture"): "attach_texture",
                 ("attach", "normal"): "attach_normal"}


def _clean_paths(d) -> Dict[str, str]:
    """Keep only the texture kinds we know, with a non-blank value.

    A blank field in the editor means "fall back to the default", never "write an
    empty path" - an entry with an empty texture string is one the game can't load.
    """
    known = set(TEXTURE_KINDS.values())
    return {str(k): str(v).replace("\\", "/").strip()
            for k, v in (d or {}).items()
            if str(k) in known and str(v).strip()}


#: A faction folder name, as it appears under ``data/ui/units``. Anything the
#: page sends is checked against this before it becomes part of a path: the
#: folder list is the one place a card import takes a directory name from the
#: browser, and a name that is not a plain folder name has no business there.
_FOLDER_OK = re.compile(r"^[A-Za-z0-9._-]+$")


def _folder_list(v) -> List[str]:
    """Clean a list of faction folder names, dropping anything path-shaped."""
    out: List[str] = []
    for x in (v or []):
        name = str(x).strip().lower()
        if name and name not in (".", "..") and _FOLDER_OK.match(name) and name not in out:
            out.append(name)
    return out


MOUNT_TYPES = ("none", "horse", "camel", "elephant")


def _clean_anims(v) -> Optional[List[Dict[str, str]]]:
    """The browser's animation records, names trimmed; the mount type is
    lower-cased, the skeletons keep the case typed (the game finds a skeleton
    by its exact name: a lower-cased one crashed a battle as missing, user
    report 2026-12-02). None stays None."""
    if v is None:
        return None
    out: List[Dict[str, str]] = []
    for a in v or []:
        if not isinstance(a, dict):
            continue
        out.append({"mount_type": str(a.get("mount_type") or "").strip().lower(),
                    "primary": str(a.get("primary") or "").strip(),
                    "secondary": str(a.get("secondary") or "").strip()})
    return out


def models_without_skin(known, names, owners) -> List[str]:
    """``entry (its factions)`` for each entry with skins, but none for one of
    ``owners``: the game draws nothing for them."""
    out = []
    for name in dict.fromkeys(names):
        e = (known or {}).get(name.lower())
        have = {t.faction.lower() for t in e.main_textures} if e else set()
        lost = [f for f in owners if f not in have] if have else []
        if lost:
            out.append(f"{name} ({', '.join(lost[:4])}{'…' if len(lost) > 4 else ''})")
    return out


def _plan_soldiers(plan: EditPlan, mod, block: str, req: EditRequest) -> str:
    """The unit's men as an M2EX pool of models, or as a soldier line again."""
    tiers = req.soldiers.get("tiers")
    mixed = bool(edu_mod.soldier_slots(block))
    if tiers is None:
        if mixed:
            plan.changes.append("one model at each armour level again")
        return edu_mod.one_soldier_model(block)
    if not mixed and not getattr(mod, "m2ex", False):
        plan.errors.append(_i18n.msg(
            "eng.edit.mixed_needs_m2ex",
            "only M2EX reads a unit of several models, and this mod is not marked as running on it. "
            "If it does, tick that on its Home card"))
        return block
    skeleton = str(req.soldiers.get("skeleton") or "").strip()
    want = [(int(t.get("level") or 0), [str(m).strip() for m in t.get("models") or () if str(m).strip()])
            for t in tiers]
    if not want or any(not models for _level, models in want):
        plan.errors.append(_i18n.msg("eng.edit.mixed_level_empty",
                                     "every armour level of the unit needs at least one model"))
        return block
    levels = [level for level, _models in want]
    if len(set(levels)) != len(levels):
        plan.errors.append(_i18n.msg("eng.edit.mixed_level_twice",
                                     "two of the unit's pools are for the same armour level"))
        return block
    known = set(mod.modeldb.by_name()) | {n.lower() for n, _raw, _pad in plan.new_entries}
    known |= {new.lower() for new in plan.entry_renames.values()}
    lost = [m for m in dict.fromkeys([skeleton] + [m for _level, models in want for m in models])
            if m and m.lower() not in known]
    if lost:
        plan.errors.append(_i18n.msg("eng.edit.mixed_model_missing",
                                     "not in this mod's model entries: {names}", names=", ".join(lost)))
        return block
    out = edu_mod.set_soldier_pools(block, skeleton, want)
    if out != block:
        plan.changes.append("models: " + "; ".join(
            f"armour {level}: {', '.join(models)}" for level, models in sorted(want)))
    u = edu_mod.parse_text(out).units[0]
    slots = mod_faction_slots(mod)
    # an entry this same save edits may get its skin with it
    mine = {m.entry for m in req.model_edits}
    short = [] if u.mercenary_unit else models_without_skin(
        mod.modeldb.by_name(), [m for _level, models in want for m in models if m.lower() not in mine],
        [f for f in dict.fromkeys(x.lower() for x in u.ownership) if not slots or f in slots])
    if short:
        plan.warnings.append(_i18n.msg(
            "eng.edit.mixed_without_skin",
            "no skin for a faction that has the unit, so those men are not drawn: {names}",
            names=", ".join(short[:4]) + ("…" if len(short) > 4 else "")))
    return out


def request_from_dict(d: dict) -> EditRequest:
    dops = d.get("delete_options") or {}
    return EditRequest(
        unit=d.get("unit") or "",
        new_type=(d.get("new_type") or "").strip(),
        new_dictionary=(d.get("new_dictionary") or "").strip(),
        raw_block=d.get("raw_block") or "",
        field_overrides={str(k): str(v) for k, v in (d.get("field_overrides") or {}).items()},
        remove_fields=[str(x) for x in (d.get("remove_fields") or [])],
        soldiers=d.get("soldiers"),
        tier=None if d.get("tier") is None else str(d.get("tier")).strip(),
        tier_variant=(None if d.get("tier_variant") is None
                      else str(d.get("tier_variant")).strip()),
        loc=d.get("loc"),
        model_edits=[ModelEdit(entry=str(m.get("entry") or "").lower(),
                               new_name=(m.get("new_name") or "").strip(),
                               raw_entry=m.get("raw_entry") or "",
                               paths={int(k): str(v) for k, v in (m.get("paths") or {}).items()},
                               copies=list(m.get("copies") or []),
                               imports=list(m.get("imports") or []),
                               defaults=_clean_paths(m.get("defaults")),
                               faction_paths={str(f).lower(): _clean_paths(v)
                                              for f, v in (m.get("faction_paths") or {}).items()},
                               factions=([str(f).strip().lower()
                                          for f in m.get("factions") if str(f).strip()]
                                         if m.get("factions") is not None else None),
                               move_dir=(m.get("move_dir") or "").strip(),
                               move_shared=bool(m.get("move_shared", False)),
                               gather=bool(m.get("gather", False)),
                               animations=_clean_anims(m.get("animations")))
                     for m in (d.get("model_edits") or [])],
        new_models=[NewModel(name=(n.get("name") or "").strip().lower(),
                             clone_from=(n.get("clone_from") or "").strip().lower(),
                             dest_dir=(n.get("dest_dir") or "").strip(),
                             mesh_src=(n.get("mesh_src") or "").strip(),
                             mesh_all_lods=bool(n.get("mesh_all_lods", True)),
                             texture_src=(n.get("texture_src") or "").strip(),
                             normal_src=(n.get("normal_src") or "").strip(),
                             sprite_src=(n.get("sprite_src") or "").strip(),
                             attach_texture_src=(n.get("attach_texture_src") or "").strip(),
                             attach_normal_src=(n.get("attach_normal_src") or "").strip(),
                             apply_to_attach=bool(n.get("apply_to_attach", False)),
                             assign_to=(n.get("assign_to") or "").strip(),
                             raw_entry=n.get("raw_entry") or "",
                             files={str(k): str(v) for k, v in (n.get("files") or {}).items()},
                             skeletons={str(k).lower(): str(v) for k, v in (n.get("skeletons") or {}).items()
                                        if k and v},
                             faction_textures={str(f).strip().lower(): {k: str(v) for k, v in (t or {}).items() if v}
                                               for f, t in (n.get("faction_textures") or {}).items()
                                               if str(f).strip()},
                             texture_dir=(n.get("texture_dir") or "").strip(),
                             attach_dir=(n.get("attach_dir") or "").strip(),
                             rename={str(k): str(v) for k, v in (n.get("rename") or {}).items() if k and v},
                             replace=bool(n.get("replace", False)))
                    for n in (d.get("new_models") or [])],
        card_src=(d.get("card_src") or "").strip(),
        info_src=(d.get("info_src") or "").strip(),
        card_folders=_folder_list(d.get("card_folders")),
        info_folders=_folder_list(d.get("info_folders")),
        card_only=bool(d.get("card_only", False)),
        info_only=bool(d.get("info_only", False)),
        remove_old_icons=bool(d.get("remove_old_icons", False)),
        delete=bool(d.get("delete", False)),
        delete_options=DeleteOptions(
            remove_loc=bool(dops.get("remove_loc", True)),
            remove_models=bool(dops.get("remove_models", False)),
            remove_assets=bool(dops.get("remove_assets", False)),
            remove_icons=bool(dops.get("remove_icons", False)),
            remove_refs=bool(dops.get("remove_refs", True)),
            faction=str(dops.get("faction") or "").strip().lower()),
    )


# ---------------------------------------------------------------------------
# plan


@dataclass
class EditPlan:
    mod: Mod
    unit_type: str
    request: EditRequest
    label: str = ""                              # summary heading when no single unit owns the plan
    resolved_type: str = ""
    resolved_dict: str = ""
    edu_block: str = ""                          # the unit's block after editing
    edu_text: str = ""                           # whole file after editing ("" = unchanged)
    # M2TWEOP unit files this edit rewrites: {absolute path: new text}. Separate
    # from ``edu_text`` because an EOP unit's block does not live in the EDU -
    # editing one must leave export_descr_unit.txt byte-identical.
    eop_texts: Dict[str, str] = field(default_factory=dict)
    eop_removes: List[str] = field(default_factory=list)   # files whose last unit went
    loc_text: str = ""                           # whole file after editing ("" = unchanged)
    #: what ``text/export_units.txt`` was READ as, so the save writes it back
    #: the same way. UTF-16 is what the game wants and all but one mod in
    #: twenty has; converting the odd one out in passing is not this edit's job.
    #: See :func:`localization.read_file`.
    loc_encoding: str = localization.ENCODING
    # Files outside the EDU that name this unit's `type` and follow a rename:
    # export_descr_buildings.txt, the campaigns' descr_strat.txt /
    # campaign_script.txt, descr_mercenaries.txt, the voice bank, the mod's .lua
    # scripts. {absolute path: new text}. See :mod:`unittransfer.unitrefs`.
    ref_texts: Dict[Path, str] = field(default_factory=dict)
    ref_counts: List[Tuple[str, int]] = field(default_factory=list)  # (file, hits)
    entry_updates: Dict[str, str] = field(default_factory=dict)   # name -> new raw
    entry_renames: Dict[str, str] = field(default_factory=dict)   # old -> new
    new_entries: List[Tuple[str, str, bool]] = field(default_factory=list)  # (name, raw, pad)
    entry_deletes: List[str] = field(default_factory=list)
    #: descr_mount.txt after a delete took a mount out ("" = unchanged)
    mount_text: str = ""
    copies: List[Tuple[Path, str]] = field(default_factory=list)  # (src abs, rel under data/)
    icon_copies: List[Tuple[Path, str]] = field(default_factory=list)
    # imported icons in a format the engine can't read: re-encoded to TGA on
    # apply rather than copied byte-for-byte (see :func:`_tga_bytes`)
    icon_converts: List[Tuple[Path, str]] = field(default_factory=list)
    deletes: List[str] = field(default_factory=list)              # rel paths to remove
    changes: List[str] = field(default_factory=list)              # human-readable preview
    warnings: List[str] = field(default_factory=list)
    errors: List[str] = field(default_factory=list)

    @property
    def modeldb_touched(self) -> bool:
        return bool(self.entry_updates or self.new_entries or self.entry_deletes
                    or self.entry_renames)

    def summary(self) -> str:
        head = self.label or (
            f"delete '{self.unit_type}'" if self.request.delete
            else f"edit '{self.unit_type}'"
            + (f" -> '{self.resolved_type}'" if self.resolved_type != self.unit_type else ""))
        lines = [f"{head} in {self.mod.name}"]
        lines += ["  " + c for c in self.changes]
        lines += ["  ! " + w for w in self.warnings]
        return "\n".join(lines)


def _settle_loc_encoding(plan: "EditPlan", path: Path, text: str,
                         read_as: str) -> None:
    """Decide what ``text/export_units.txt`` is saved as, and say so if odd.

    Called where the new text is final rather than where the old text was read,
    because what can be written depends on what is being written - see
    :func:`localization.save_encoding`.
    """
    plan.loc_encoding = localization.save_encoding(text, read_as)
    note = localization.encoding_warning(path, read_as, plan.loc_encoding)
    if note:
        plan.warnings.append(note)


def _rel_under_data(mod: Mod, raw: str) -> Optional[str]:
    """Normalise a user-supplied destination to a path relative to ``data/``.

    Accepts ``data/unit_models/x``, ``unit_models/x`` or an absolute path inside
    the mod. Returns None when it would land outside ``data/`` - the game can't
    load those, and we must never write outside the mod.
    """
    s = (raw or "").replace("\\", "/").strip().strip("/")
    if not s:
        return None
    p = Path(s)
    if p.is_absolute():
        try:
            s = p.resolve().relative_to(mod.data.resolve()).as_posix()
        except ValueError:
            return None
    elif s.lower().startswith("data/"):
        s = s[5:]
    target = (mod.data / s).resolve()
    try:
        target.relative_to(mod.data.resolve())
    except ValueError:
        return None
    return s.strip("/")


def _model_users(mod: Mod, skip_unit: str = "") -> Dict[str, List[str]]:
    """model entry name (lower) -> the unit types / mounts that reference it."""
    users: Dict[str, List[str]] = {}
    for u in mod.edu.units:
        if u.type == skip_unit:
            continue
        for m in u.model_names():
            users.setdefault(m.lower(), []).append(u.type)
    for mount_name, model in mod.mount_uses:
        users.setdefault(model, []).append(f"mount:{mount_name}")
    return users


def _shoots(unit) -> bool:
    return len(unit.stat_pri) > 2 and unit.stat_pri[2].strip().lower() not in ("", "no")


def _primary_skeletons(entry, mounted: bool) -> List[str]:
    """The body skeletons ``entry`` plays on foot, or on a mount."""
    return [a.primary_skeleton.lower() for a in entry.animations if (a.mount_type.lower() != "none") == mounted]


def skeleton_misfit(mod: Mod, unit, model: str) -> str:
    """Why ``unit``'s soldier line should not follow to ``model``, or "".

    The soldier line's model animates every man of the unit, so a new one has to
    move like the weapons it is given: a bowman on a spearman's skeleton stands
    and does nothing, and a sidearm with no skeleton of its own stops the
    battle. Told by the mod's own units, never by a skeleton's name (measured
    2026-12-23: of 28 and 32 skeletons missile units play, 0 and 3 are also some
    melee unit's). Only what the change would lose is said: a unit that has
    always broken a rule here is its author's business."""
    entries = mod.modeldb.by_name()
    old, new = entries.get(unit.soldier_model.lower()), entries.get(model.lower())
    if old is None or new is None or old.skeletons() == new.skeletons():
        return ""
    mounted = bool(unit.mount)
    was, now = _primary_skeletons(old, mounted), _primary_skeletons(new, mounted)
    if was and not now:
        return (_i18n.msg("eng.edit.misfit_no_rider", "{model} has no animations for riding", model=model) if mounted
                else _i18n.msg("eng.edit.misfit_only_rider", "{model} only has animations for riding", model=model))
    second = bool(unit.stat_sec) and unit.stat_sec[0].strip() not in ("", "0")
    if second and any(a.secondary_skeleton for a in old.animations) and not any(a.secondary_skeleton for a in new.animations):
        return _i18n.msg("eng.edit.misfit_no_second", "{model} has no skeleton for the unit's second weapon", model=model)
    if set(was) & set(now):
        return ""
    kinds: Dict[bool, set] = {True: set(), False: set()}
    for u in mod.edu.units:
        e = entries.get(u.soldier_model.lower())
        if e is not None and u.type != unit.type:
            kinds[_shoots(u)].update(_primary_skeletons(e, bool(u.mount)))
    shoots = _shoots(unit)
    if now and not set(now) & kinds[shoots] and set(now) & kinds[not shoots]:
        return (_i18n.msg("eng.edit.misfit_melee", "{skeleton} is only played by melee units here, and this unit shoots", skeleton=now[0]) if shoots
                else _i18n.msg("eng.edit.misfit_missile", "{skeleton} is only played by missile units here, and this unit does not shoot", skeleton=now[0]))
    return ""


# The game only reads these for a card; anything else a user picks in the browse
# dialog gets converted rather than copied to a name the engine will ignore.
ICON_NATIVE_EXTS = (".tga", ".dds")


def _tga_bytes(src: Path) -> bytes:
    """Re-encode an imported image as a 32-bit TGA.

    A .png or .jpg copied straight in would sit there under the right *name* and
    still never render - the engine reads .tga/.dds only - so importing one of
    those silently produces a unit with no card. Pillow already ships with the
    tool for the icon previews, so converting costs nothing.
    """
    from io import BytesIO
    from PIL import Image
    with Image.open(src) as im:
        im = im.convert("RGBA")
        buf = BytesIO()
        im.save(buf, format="TGA")
        return buf.getvalue()


def _same_file(a: Path, b: Path) -> bool:
    """Whether two paths name the same file on disk, case and links included."""
    try:
        return a.is_file() and b.is_file() and a.samefile(b)
    except OSError:
        return False


def _resolve_icon_src(mod: Mod, src_str: str) -> Optional[Path]:
    """The file an imported card comes from: off disk, or already in the mod.

    The editor's "replace for every faction" offers two sources - a picture
    picked from anywhere on disk (an absolute path) and one of the unit's own
    existing cards, which the page only knows by its path under the mod's
    ``data/`` (that is what ``icon_variants`` reports). Both arrive in the same
    field, so both are resolved here; a mod-relative one is confined to the
    mod's own data folder, since a card the tool is about to copy into thirty
    faction folders is not a place to accept ``../``.
    """
    if not src_str:
        return None
    src = Path(src_str)
    # only an ABSOLUTE path is taken as a file off disk: a relative one is the
    # page naming a file inside the mod, and resolving it against whatever the
    # server's working directory happens to be would be an accident waiting
    if src.is_absolute() and src.is_file():
        return src
    try:
        cand = (mod.data / src_str.replace("\\", "/")).resolve()
        root = mod.data.resolve()
    except OSError:
        return None
    if cand.is_file() and (cand == root or root in cand.parents):
        return cand
    return None


def _plan_icon_import(plan: "EditPlan", mod: Mod, unit, req: "EditRequest") -> None:
    """Place an imported card / info card in every owning faction's folder.

    The game looks the card up in ``ui/units/<the player's faction>/`` under the
    unit's *dictionary* name, not wherever the file came from - so one import has
    to fan out to a copy per owning faction, renamed. The ``mercs``/``merc``
    fallback folder is included too, since a unit whose ``*_pic_dir`` isn't
    pinned falls back to it.

    Ownership is read from this same save's edits, so importing a card and
    changing ownership in one go still lands the file where the *new* factions
    will look.

    ``card_folders`` / ``info_folders`` narrow that fan-out to the folders the
    user ticked. A mod that ships different art per faction is not always wrong
    to, so "replace it for these two and leave the rest" is a real request; an
    empty list keeps the old meaning, which is all of them.
    """
    if not (req.card_src or req.info_src):
        return
    raw = req.field_overrides.get("ownership")
    own = ([f for f in (x.strip().lower() for x in raw.replace(",", " ").split()) if f]
           if raw is not None else [f.lower() for f in unit.ownership])
    # slave alone still needs a folder; slave alongside real factions does not
    folders = [f for f in own if f != "slave"] or own

    for kind, src_str, merc_folder, base_dir, stem_fmt, chosen in (
            ("card", req.card_src, MERC_CARD_DIR, "ui/units", "#{}", req.card_folders),
            ("info", req.info_src, MERC_INFO_DIR, "ui/unit_info", "{}_info",
             req.info_folders)):
        if not src_str:
            continue
        want = chosen or list(dict.fromkeys(folders + [merc_folder]))
        src = _resolve_icon_src(mod, src_str)
        if src is None:
            plan.errors.append(_i18n.msg("eng.edit.image_not_found", "{kind} image not found: {src_str}", kind=kind, src_str=src_str))
            continue
        native = src.suffix.lower() in ICON_NATIVE_EXTS
        ext = src.suffix.lower() if native else ".tga"
        fname = stem_fmt.format(plan.resolved_dict) + ext
        dests = [f"{base_dir}/{folder}/{fname}" for folder in dict.fromkeys(want)]
        if chosen and (req.card_only if kind == "card" else req.info_only):
            for _abs, old, k in _unit_icon_files(mod, plan.resolved_dict):
                if k == kind and old.split("/")[2] not in want and old not in plan.deletes:
                    plan.deletes.append(old)
                    plan.changes.append(f"{kind} removed from {old.split('/')[2]}: only the chosen folders keep it")
        if not dests:
            plan.warnings.append(
                _i18n.msg("eng.edit.has_no_ownership_so_there_is", "'{type}' has no ownership, so there is no faction folder to put the {kind} in", type=unit.type, kind=kind))
            continue
        # A folder outside the unit's ownership is written anyway - the user
        # asked for it and a mod may well pin a card somewhere the EDU does not
        # mention - but it is said out loud, because the game will not read it
        # under a faction that cannot field the unit.
        stray = [f for f in want if f not in folders and f != merc_folder]
        if stray:
            plan.warnings.append(_i18n.msgN(
                "eng.edit.not_in_ownership_so_game_will_not_look", len(stray),
                "{kind}: {folders} is not in '{type}'s ownership, so the game will not look "
                "for the {kind} there",
                "{kind}: {folders} are not in '{type}'s ownership, so the game will not look "
                "for the {kind} there",
                kind=kind, folders=', '.join(stray), type=unit.type))
        written = 0
        for rel in dests:
            # Picking one of the unit's own pictures to spread everywhere makes
            # the file its own destination in the folder it already lives in.
            # Copying it onto itself is at best a no-op and at worst truncates
            # it, so that one folder is left as it is.
            if native and _same_file(mod.data / rel, src):
                continue
            if native:
                plan.icon_copies.append((src, rel))
            else:
                plan.icon_converts.append((src, rel))
            written += 1
        if not written:
            plan.changes.append(
                f"{kind} '{src.name}' is already the picture in every folder "
                f"this unit is looked up under - nothing to copy")
            continue
        scope = ("every folder this unit is looked up under"
                 if not chosen else ", ".join(dict.fromkeys(want)))
        plan.changes.append(
            f"{kind} imported from {src.name} -> {written} faction folder(s) "
            f"as {fname} ({scope})"
            + ("" if native else f" (converted from {src.suffix})"))
        # A card living under the OLD dictionary name in those same folders would
        # keep winning the lookup after a rename, so flag it rather than leaving
        # two files that differ only by name.
        if plan.resolved_dict != unit.dictionary:
            plan.warnings.append(
                _i18n.msg("eng.edit.written_under_the_new_dictionary_tick", "{kind} written under the new dictionary '{resolved_dict}' - tick 'remove the old icons' to drop the '{dictionary}' ones", kind=kind, resolved_dict=plan.resolved_dict, dictionary=unit.dictionary))


def _unit_icon_files(mod: Mod, dictionary: str) -> List[Tuple[Path, str, str]]:
    """Every card/info file on disk for a dictionary: (abs, rel, new-name stem).

    Icons are found by faction folder + dictionary, so a rename has to touch all
    of them - not just the one the browser happens to show.
    """
    out: List[Tuple[Path, str, str]] = []
    for base, pattern, kind in ((mod.ui_units_dir, f"*/#{dictionary}.tga", "card"),
                                (mod.ui_unit_info_dir, f"*/{dictionary}_info.tga", "info")):
        if not base.is_dir():
            continue
        for p in sorted(base.glob(pattern)):
            out.append((p, p.relative_to(mod.data).as_posix(), kind))
    if not out and mod.rome_root is not None and mod.root != mod.rome_root:
        # a unit of Rome's own in a mod that ships no picture of it: the game's
        from . import gamepack
        for folder, leaf, kind in (("ui/units", f"#{dictionary}.tga", "card"), ("ui/unit_info", f"{dictionary}_info.tga", "info")):
            for faction in [*mod.faction_cultures, "mercs", "merc"]:
                p = gamepack.lookup_own(f"{folder}/{faction}/{leaf}", mod)
                if p is not None:
                    out.append((p, f"{folder}/{faction}/{leaf}", kind))
    return out


def icon_variants(mod: Mod, dictionary: str) -> Dict[str, List[dict]]:
    """``{'card': [...], 'info': [...]}`` - the DISTINCT pictures, and who shares each.

    A unit's card is looked up under the *player's* faction folder, so a mod may
    ship one picture for ten factions or ten different ones. The editor showed
    whichever folder happened to be found first, which is a lie the moment two of
    them differ. Files are grouped by content hash, so "the same picture in ten
    folders" is one row with ten factions on it.
    """
    out: Dict[str, List[dict]] = {"card": [], "info": []}
    groups: Dict[Tuple[str, str], dict] = {}
    for abs_p, rel, kind in _unit_icon_files(mod, dictionary):
        try:
            digest = hashlib.sha1(abs_p.read_bytes()).hexdigest()
        except OSError:
            continue
        faction = rel.split("/")[-2]
        key = (kind, digest)
        row = groups.get(key)
        if row is None:
            row = {"rel": rel, "factions": [], "bytes": abs_p.stat().st_size}
            groups[key] = row
            out[kind].append(row)
        row["factions"].append(faction)
    for rows in out.values():
        for row in rows:
            row["factions"].sort()
    return out


def icon_coverage(mod: Mod, unit) -> Dict[str, List[dict]]:
    """Missing faction pictures, their fielding reasons and effective fallback.

    This is a read-only report. Recruitment includes explicit faction clauses;
    it does not claim that every other recruitment requirement can be met.
    """
    from . import buildings, gamepack

    owners = set(buildings._expand_factions(mod, unit.ownership))
    recruiters = mod.recruiting_factions.get(unit.type.lower(), set())
    factions = sorted(owners | recruiters)
    out: Dict[str, List[dict]] = {"card": [], "info": []}
    packs = mod._icon_packs()
    # A folder is listed at most once in this request, including a fresh folder
    # whose mtime Mod._dir_index deliberately treats as racy across requests.
    folders = {}
    for kind, base, stem, pinned, merc in (
            ("card", mod.ui_units_dir, f"#{unit.dictionary}", unit.card_pic_dir, "mercs"),
            ("info", mod.ui_unit_info_dir, f"{unit.dictionary}_info", unit.info_pic_dir, "merc")):
        found = {}

        def picture(folder):
            if folder not in found:
                found[folder] = ""
                for ext in (".tga", ".dds"):
                    rel = f"{base.relative_to(mod.data).as_posix()}/{folder}/{stem}{ext}"
                    directory = base / folder
                    if directory not in folders:
                        folders[directory] = mod._dir_index(directory)
                    packed = any(prefix + rel.lower() in pack.entries
                                 for pack, prefix in packs)
                    if (stem.lower() + ext in folders[directory] or packed
                            or gamepack.exists(rel, mod)):
                        found[folder] = rel
                        break
            return found[folder]

        if unit.mercenary_unit:
            fallback = picture(merc)
            if not mod.faction_unit_cards:
                if not fallback:
                    out[kind].append({"faction": merc, "reasons": [],
                                      "fallback": "", "severity": "warning",
                                      "shared": True})
                continue
        else:
            # An existing pinned picture covers everyone, before faction lookup.
            if pinned and picture(pinned):
                continue
            fallback = ""
        for faction in factions:
            if picture(faction):
                continue
            out[kind].append({
                "faction": faction,
                "reasons": (["ownership"] if faction in owners else [])
                           + (["recruitment"] if faction in recruiters else []),
                "fallback": fallback,
                "severity": "note" if fallback else "warning",
            })
    return out


def _raw_block(plan: "EditPlan", unit, req: EditRequest) -> str:
    """The block a plan starts from: the file's, or the one typed in Code View.

    Hand-edited text is checked before it is trusted with the file. Text that no
    longer reads as exactly one unit block is refused outright - the save
    replaces one block, so a second `type` line would be swallowed into the
    first one's slot - and the plan falls back to what is on disk.

    A `type` line renamed in the text is allowed but flagged, exactly as
    renaming it in the field boxes is: only the Identity tab's rename chases the
    name through recruitment, the campaigns and the voice bank
    (:func:`_plan_type_refs`). If the Identity tab *is* renaming as well, that
    rename wins - step 5 rewrites the line either way.
    """
    if not req.raw_block:
        return unit.raw
    from . import codeview
    try:
        doc = codeview.parse("edu", req.raw_block)
    except codeview.CodeViewError as e:
        plan.errors.append(_i18n.msg("eng.edit.the_edited_text_isnt_a_valid", "the edited text isn't a valid unit block: {message}", message=e.message))
        return unit.raw
    if doc.ident != unit.type and not req.new_type:
        plan.warnings.append(
            _i18n.msg("eng.edit.the_text_renames_type_to_nothing", "the text renames `type` to '{ident}' - nothing else in the mod follows that. Use the Identity tab's rename to update the files that recruit this unit.", ident=doc.ident))
    if req.raw_block != unit.raw:
        plan.changes.append("unit block edited as text")
    return req.raw_block


def plan_edit(mod: Mod, req: EditRequest) -> EditPlan:
    unit = mod.edu.by_type().get(req.unit)
    if unit is None:
        raise KeyError(_i18n.msg("eng.edit.unit_not_found_in", "unit {unit} not found in {name}", unit=repr(req.unit), name=mod.name))
    plan = EditPlan(mod=mod, unit_type=req.unit, request=req,
                    resolved_type=req.new_type or req.unit,
                    resolved_dict=req.new_dictionary or unit.dictionary)
    if req.delete:
        return _plan_delete(plan, unit)

    by_type = mod.edu.by_type()
    if req.new_type and req.new_type != unit.type and req.new_type in by_type:
        plan.errors.append(_i18n.msg("eng.edit.a_unit_called_already_exists_in", "a unit called '{new_type}' already exists in {name}", new_type=req.new_type, name=mod.name))

    block = _raw_block(plan, unit, req)
    db = mod.modeldb
    entries = db.by_name()

    # ---- 1) new modeldb entries (cloned from one the unit already uses) ----
    taken = set(entries.keys()) | {n.lower() for n, _, _ in plan.new_entries}
    for nm in req.new_models:
        _plan_new_model(plan, mod, nm, entries, taken)

    # ---- 2) edits to existing entries ----
    for me in req.model_edits:
        _plan_model_edit(plan, mod, me, entries, taken)

    # EDU refs must follow a renamed entry, or the unit points at nothing
    if plan.entry_renames:
        block = edu_mod.rewrite_block(block, model_map=plan.entry_renames)

    # ---- 3) EDU fields ----
    for label in req.remove_fields:
        key = edu_mod.split_label(label)[0]
        if key in PROTECTED_FIELDS:
            plan.errors.append(
                _i18n.msg("eng.edit.cannot_be_removed_a_unit_block", "'{key}' cannot be removed - a unit block is defined by it (rename or edit it instead)", key=key))
        elif key in ("category", "class"):
            plan.warnings.append(_i18n.msg("eng.edit.removing_the_game_needs_it_on", "removing '{key}' - the game needs it on every unit", key=key))
    if req.field_overrides or req.remove_fields:
        before = block
        block = edu_mod.apply_field_edits(block, req.field_overrides, req.remove_fields)
        if block != before:
            for label, val in sorted(req.field_overrides.items()):
                plan.changes.append(f"{label} = {val}")
            for label in req.remove_fields:
                plan.changes.append(f"removed field '{label}'")

    if req.soldiers is not None:
        block = _plan_soldiers(plan, mod, block, req)

    # ---- 3b) the tool's own tier metadata ----
    if req.tier is not None or req.tier_variant is not None:
        marks = {}
        if req.tier is not None:
            marks["tier"] = req.tier
        if req.tier_variant is not None:
            marks["variant"] = req.tier_variant
        before = block
        block = edu_mod.set_marker(block, **marks)
        if block != before:
            plan.changes.append(
                "tier = " + (", ".join(f"{k}={v or '(none)'}"
                                       for k, v in sorted(marks.items())))
                + " (the toolkit's own note, not a game field)")

    # ---- 4) point EDU slots at the new entries (only ones that really planned) ----
    planned = {n for n, _raw, _pad in plan.new_entries}
    planned |= {nm.name for nm in req.new_models if nm.replace and nm.name in plan.entry_updates}
    for nm in req.new_models:
        if nm.assign_to and nm.name in planned:
            block = edu_mod.set_model_slot(block, nm.assign_to, nm.name)
            plan.changes.append(f"{nm.assign_to} -> {nm.name}")
            # A slot past the end of armour_ug_models APPENDS a tier, and a tier
            # with no armour_ug_levels entry of its own is one the game can never
            # reach - the two lists are read position by position.
            if edu_mod.split_label(nm.assign_to)[0] == "armour_ug_models":
                levelled = edu_mod.sync_armour_levels(block)
                if levelled != block:
                    block = levelled
                    plan.changes.append(
                        "armour_ug_levels extended so the new tier has a level to "
                        "trigger it")

    # ---- 5) type / dictionary rename ----
    if req.new_type and req.new_type != unit.type:
        block = edu_mod.rewrite_block(block, type_new=req.new_type)
        plan.changes.append(f"type '{unit.type}' -> '{req.new_type}'")
        _plan_type_refs(plan, mod, unit.type, req.new_type)
    if req.new_dictionary and req.new_dictionary != unit.dictionary:
        block = edu_mod.rewrite_block(block, dict_new=req.new_dictionary)
        plan.changes.append(f"dictionary '{unit.dictionary}' -> '{req.new_dictionary}'")

    plan.edu_block = block
    # 135: a soldier line that now names another entry animates the men by it
    lead = edu_mod.parse_text(block).units
    if lead and lead[0].soldier_model.lower() not in (unit.soldier_model.lower(), *plan.entry_renames.values()):
        why = skeleton_misfit(mod, unit, lead[0].soldier_model)
        if why:
            plan.warnings.append(_i18n.msg("eng.edit.soldier_misfit", "the soldier line would animate the unit by {model}: {why}. Keep the old model there and give the look through the armour upgrades.", model=lead[0].soldier_model, why=why))
    if edu_mod.soldier_slots(block):
        extra = [k for k in ("soldier", "armour_ug_levels", "armour_ug_models")
                 if k in dict(edu_mod.block_fields(block))]
        if extra:
            plan.errors.append(_i18n.msg("eng.edit.mixed_unit_lines", "{unit} is a mixed unit: its `soldiers` block holds its models and their armour levels, and the game stops on a {line} line beside it. Change the models in the block instead.", unit=unit.type, line=", ".join(extra)))
    # 39: the engine's ceilings, as warnings and only the ones this save
    # introduces - a unit already past one is somebody else's decision, and
    # saying so on every save of an unrelated field would bury the ones that
    # are new
    caps = educeil.limits(mod)
    before = {f["message"] for f in educeil.unit_findings(unit.raw, unit.type, caps)}
    for f in educeil.unit_findings(block, req.new_type or unit.type, caps):
        if f["message"] not in before:
            plan.warnings.append(_i18n.msg("eng.edit.engine_ceiling", "engine ceiling: {message} ({source})", message=f['message'], source=f['source']))
    # A renamed entry has to be chased through the WHOLE file: any other unit
    # still naming the old entry would point at nothing once it's gone.
    if plan.entry_renames:
        others = sorted({u.type for u in mod.edu.units if u.type != unit.type
                         and any(m in plan.entry_renames for m in u.model_names())})
        if others:
            plan.changes.append(
                f"{len(others)} other unit(s) repointed at the renamed entry: "
                f"{', '.join(others[:4])}{'…' if len(others) > 4 else ''}")
        mounted = sorted({n for n, m in mod.mount_uses
                          if m in plan.entry_renames})
        if mounted:
            plan.warnings.append(
                _i18n.msg("eng.edit.mount_s_name_the_renamed_entry", "mount(s) {mounted} name the renamed entry in descr_mount.txt - that file is not rewritten, fix it by hand.", mounted=', '.join(mounted)))
    if block != unit.raw or plan.entry_renames:
        _take_split(plan, _replace_block(mod, unit, block, model_map=plan.entry_renames))

    # ---- 6) localisation ----
    old_entry = mod.loc.get(unit.dictionary)
    loc = req.loc if req.loc is not None else None
    dict_changed = plan.resolved_dict != unit.dictionary
    if loc is not None or dict_changed:
        name = (loc or {}).get("name", (old_entry.name if old_entry else "") or "")
        descr = (loc or {}).get("descr", (old_entry.descr if old_entry else "") or "")
        short = (loc or {}).get("descr_short",
                                (old_entry.descr_short if old_entry else "") or "")
        text, loc_read_as = localization.read_for_edit(mod.export_units_path, mod)
        text = localization.upsert_record(text, plan.resolved_dict, name, descr, short)
        if dict_changed:
            others = [u.type for u in mod.edu.units
                      if u.type != unit.type and u.dictionary == unit.dictionary]
            if others:
                plan.warnings.append(
                    _i18n.msg("eng.edit.is_also_used_by_its_old", "'{dictionary}' is also used by {others}{x} - its old text entry is kept.", dictionary=unit.dictionary, others=', '.join(others[:3]), x='…' if len(others) > 3 else ''))
            else:
                text = localization.remove_record(text, unit.dictionary)
                plan.changes.append(f"text entry '{unit.dictionary}' removed")
            plan.changes.append(f"text entry '{plan.resolved_dict}' written")
        elif loc is not None:
            plan.changes.append("name / description updated")
        plan.loc_text = text
        _settle_loc_encoding(plan, mod.export_units_path, text, loc_read_as)

    # ---- 7) icons follow a dictionary rename ----
    if dict_changed:
        icons = _unit_icon_files(mod, unit.dictionary)
        for abs_p, rel, kind in icons:
            new_name = (f"#{plan.resolved_dict}.tga" if kind == "card"
                        else f"{plan.resolved_dict}_info.tga")
            new_rel = rel.rpartition("/")[0] + "/" + new_name
            plan.icon_copies.append((abs_p, new_rel))
            plan.changes.append(f"icon copied to {new_rel}")
            if req.remove_old_icons:
                plan.deletes.append(rel)
        if not icons:
            plan.warnings.append(
                _i18n.msg("eng.edit.no_unit_card_found_for_the", "no unit card found for '{dictionary}' - the renamed unit will need data/ui/units/<faction>/#{resolved_dict}.tga.", dictionary=unit.dictionary, resolved_dict=plan.resolved_dict))

    # ---- 8) an imported card / info card fans out to every owning faction ----
    _plan_icon_import(plan, mod, unit, req)

    if not (plan.edu_text or plan.loc_text or plan.modeldb_touched
            or plan.copies or plan.icon_copies or plan.icon_converts
            or plan.deletes or plan.ref_texts):
        plan.changes.append("no changes")
    return plan


def _plan_type_refs(plan: EditPlan, mod: Mod, old: str, new: str) -> None:
    """Chase a renamed unit ``type`` through every other file that names it.

    A unit type is a plain string, and recruitment, the campaigns, the voice bank
    and the mod's Lua all refer to the unit by it - none of which the EDU knows
    about. Renaming the block alone used to leave all of those pointing at a unit
    that no longer exists, which the editor could only warn about. Now they are
    rewritten with it (and backed up with it, so one Undo puts everything back).
    """
    res = unitrefs.rename_refs(mod, old, new)
    plan.ref_texts = dict(res.texts)
    plan.ref_counts = res.counts()
    if res.refs:
        total = len(res.refs)
        where = ", ".join(f"{f} ({n})" for f, n in plan.ref_counts[:4])
        plan.changes.append(
            f"{total} reference(s) to '{old}' rewritten in "
            f"{len(plan.ref_counts)} other file(s): {where}"
            f"{'…' if len(plan.ref_counts) > 4 else ''}")
    else:
        plan.changes.append(f"no other file names '{old}'")
    if res.case_refs:
        # Deliberately not rewritten: these files hold other namespaces too (an
        # engine, a mount, a building can share a unit's name), and a
        # case-blind rewrite would rename those as well.
        spots = ", ".join(r.label() for r in res.case_refs[:5])
        plan.warnings.append(
            _i18n.msg("eng.edit.place_s_spell_with_different_capitalisation", "{case_refs_n} place(s) spell '{old}' with different capitalisation and were NOT rewritten - check them by hand: {spots}{x}", case_refs_n=len(res.case_refs), old=old, spots=spots, x='…' if len(res.case_refs) > 5 else ''))


def bmdb_request_from_dict(d: dict) -> EditRequest:
    """Parse a *mod-wide* modeldb edit - the same body as an edit request minus
    the unit, so the browser can post the exact payload the unit editor builds."""
    return request_from_dict({"model_edits": d.get("model_edits"),
                              "new_models": d.get("new_models"), "unit": ""})


def plan_bmdb(mod: Mod, req: EditRequest) -> EditPlan:
    """Plan modeldb edits that belong to no particular unit (bmdb mode).

    Same engine as :func:`plan_edit` - the entry editor, the new-entry cloner and
    the folder standardiser are shared verbatim - but nothing here reads or writes
    a unit block *except* to chase a renamed entry through the whole EDU, which is
    mandatory: units name their models by string, so a rename that stopped at the
    modeldb would leave every user of the entry pointing at nothing.
    """
    names = [me.entry for me in req.model_edits] + [nm.name for nm in req.new_models]
    plan = EditPlan(mod=mod, unit_type="", request=req,
                    label=f"edit {len(names)} battle-model "
                          f"entr{'y' if len(names) == 1 else 'ies'}",
                    resolved_type=", ".join(names[:3]) + ("…" if len(names) > 3 else ""))
    entries = mod.modeldb.by_name()
    taken = set(entries.keys())
    for nm in req.new_models:
        _plan_new_model(plan, mod, nm, entries, taken)
        if nm.assign_to:
            plan.warnings.append(
                _i18n.msg("eng.edit.bmdb_mode_edits_no_unit_so", "'{name}': bmdb mode edits no unit, so nothing was pointed at the new entry - set '{assign_to}' in the unit editor.", name=nm.name, assign_to=nm.assign_to))
    for me in req.model_edits:
        _plan_model_edit(plan, mod, me, entries, taken)

    if plan.entry_renames:
        users = sorted({u.type for u in mod.edu.units
                        if any(m in plan.entry_renames for m in u.model_names())})
        if users:
            # the rename is chased through EOP unit files too - an EOP unit naming
            # the old entry would break exactly like an EDU one
            _take_split(plan, eop.compose(mod, eop.rewrite_all(
                mod.edu.units,
                lambda raw: edu_mod.rewrite_block(raw, model_map=plan.entry_renames))))
            plan.changes.append(
                f"{len(users)} unit(s) repointed at the renamed entr"
                f"{'y' if len(plan.entry_renames) == 1 else 'ies'}: "
                f"{', '.join(users[:4])}{'…' if len(users) > 4 else ''}")
        mounted = sorted({n for n, m in mod.mount_uses
                          if m in plan.entry_renames})
        if mounted:
            plan.warnings.append(
                _i18n.msg("eng.edit.mount_s_name_the_renamed_entry", "mount(s) {mounted} name the renamed entry in descr_mount.txt - that file is not rewritten, fix it by hand.", mounted=', '.join(mounted)))
    if not (plan.edu_text or plan.modeldb_touched or plan.copies or plan.deletes):
        plan.changes.append("no changes")
    return plan


def me_dest_dir(me: ModelEdit, idx: int) -> str:
    """Fallback destination folder for a file dropped onto an existing slot:
    the folder the slot's current path lives in."""
    cur = me.paths.get(idx, "")
    return cur.rsplit("/", 1)[0] if "/" in cur else "unit_models"


def _plan_file_copy(plan: EditPlan, mod: Mod, src: Path, dest_dir: str, name: str = "") -> Optional[str]:
    """Queue a copy of ``src`` into ``data/<dest_dir>/``, called ``name`` when
    one is given, and return its rel path."""
    rel_dir = _rel_under_data(mod, dest_dir)
    if rel_dir is None:
        plan.errors.append(_i18n.msg("eng.edit.destination_is_outside_the_mods_data", "destination '{dest_dir}' is outside the mod's data folder", dest_dir=dest_dir))
        return None
    if not src or not str(src).strip():
        plan.errors.append(_i18n.msg("eng.edit.no_source_file_given_for_a", "no source file given for a copy"))
        return None
    if not src.is_file():
        plan.errors.append(_i18n.msg("eng.edit.source_file_not_found", "source file not found: {src}", src=src))
        return None
    name = name or src.name
    rel = f"{rel_dir}/{name}" if rel_dir else name
    target = mod.data / rel
    if target.exists() and target.resolve() == src.resolve():
        return rel                                   # already the file in place
    plan.copies.append((src, rel))
    plan.changes.append(f"copy {src.name} -> data/{rel}")
    for pbr, pbr_rel in zip(modeldb.pbr_beside(src.name), modeldb.pbr_beside(rel)):
        if src.with_name(pbr).is_file():         # M2EX's PBR files go where their texture goes
            plan.copies.append((src.with_name(pbr), pbr_rel))
            plan.changes.append(f"copy {pbr} -> data/{pbr_rel}")
    if target.exists():
        plan.warnings.append(_i18n.msg("eng.edit.data_already_exists_and_will_be", "data/{rel} already exists and will be overwritten (backed up first, so Undo restores it).", rel=rel))
    return rel


# ---------------------------------------------------------------------------
# battle-model entry edits: faction records, per-faction textures, and the
# "one folder per model" layout


# The layout the editor standardises on: meshes sit directly in the model's
# folder, every texture/normal in a `textures` sub-folder of it. Sprites are
# left where they are - they are usually shared pack files far away from the
# model, and rehoming them would break every other entry that reads them.
TEXTURE_SUBDIR = "textures"


def _dirname(rel: str) -> str:
    rel = (rel or "").replace("\\", "/")
    return rel.rsplit("/", 1)[0] if "/" in rel else ""


def _basename(rel: str) -> str:
    return (rel or "").replace("\\", "/").rsplit("/", 1)[-1]


def _real(paths) -> List[str]:
    """De-duplicated, actually-set file paths ("0" is the format's 'none')."""
    return [p for p in dict.fromkeys(paths) if p and p != "0"]


def _same_dir(a: str, b: str) -> bool:
    """Do two data-relative folders name the same folder?

    Case-insensitively: M2TW runs on Windows, so ``unit_models/_units/Foo`` and
    ``unit_models/_Units/Foo`` ARE one folder on disk, and a mod that spells the
    mesh path one way and its textures the other (very common - the modeldb is
    hand-edited) was being told its files were "spread across 2 folders".
    """
    return (a or "").lower() == (b or "").lower()


def _under(d: str, base: str) -> bool:
    """Is ``d`` the model's own folder - ``base`` itself or its ``textures/``?

    The layout this editor standardises on puts meshes in ``base`` and textures in
    ``base/textures``, so those two are one folder as far as the user is concerned
    and must never be counted (or listed) as two.
    """
    return bool(base) and (_same_dir(d, base)
                           or _same_dir(d, f"{base}/{TEXTURE_SUBDIR}"))


def folder_info_of(slots: List[dict], name: str = "") -> dict:
    """Where a set of path slots' mesh/texture files live, and whether that is
    one folder.

    ``base`` is non-empty only when they already follow the standard layout -
    every mesh in one folder, every texture in that folder or its ``textures/``
    sub-folder (the two count as ONE folder; see :func:`_under`). Otherwise the
    files are scattered and the editor offers to standardise them.

    **Attachment textures are judged separately.** A unit's attachment set is
    usually a shared pack (``unit_models/AttachmentSets/…``) that dozens of
    entries read, exactly like a sprite: it is not this model's file to rehome,
    and its folder must not be what makes a tidy entry look untidy. So attachment
    textures count as the model's own only while they already sit under its
    folder; anywhere else they are reported in ``external_dirs`` and left alone.
    """
    def kind_of(s, group):
        return (s["kind"] in ("texture", "normal")
                and (s.get("group") == "attach") == (group == "attach"))

    meshes = _real(s["value"] for s in slots if s["kind"] == "mesh")
    main_tex = _real(s["value"] for s in slots if kind_of(s, "main"))
    attach_tex = _real(s["value"] for s in slots if kind_of(s, "attach"))
    mesh_dirs = sorted({_dirname(p) for p in meshes})
    tex_dirs = sorted({_dirname(p) for p in main_tex})

    base = ""
    if mesh_dirs and mesh_dirs[0] and all(_same_dir(d, mesh_dirs[0]) for d in mesh_dirs):
        m = mesh_dirs[0]
        if all(_under(d, m) for d in tex_dirs):
            base = m
    elif not meshes and len(tex_dirs) == 1 and tex_dirs[0].lower().endswith(
            "/" + TEXTURE_SUBDIR):
        base = tex_dirs[0][: -len("/" + TEXTURE_SUBDIR)]

    suggestion = base or next((d for d in mesh_dirs if d),
                              next((d for d in tex_dirs if d), "unit_models/" + name))
    if not base and suggestion.lower().endswith("/" + TEXTURE_SUBDIR):
        suggestion = suggestion[: -len("/" + TEXTURE_SUBDIR)]

    # attachments that already live in the model's folder move with it; the rest
    # are somebody else's shared files and only get reported
    home = base or suggestion
    owned_attach = [p for p in attach_tex if _under(_dirname(p), home)]
    external = [p for p in attach_tex if p not in owned_attach]
    textures = list(dict.fromkeys(main_tex + owned_attach))
    # 98e: the textures that are not in <home>/textures. `base` above counts a
    # texture lying in the model folder itself as tidy, because the mesh is
    # there too; but the form says textures go in its textures/, and a normal
    # map left beside the mesh is the copy a player edited for weeks without
    # the game drawing it, while the entry named the one beside the mesh.
    tex_home = f"{home}/{TEXTURE_SUBDIR}"
    stray = [p for p in textures if not _same_dir(_dirname(p), tex_home)]

    # what the UI lists: one line per real folder, with base and base/textures
    # collapsed into the single folder they are
    folders: List[str] = []
    for d in mesh_dirs + tex_dirs:
        if not any(_same_dir(d, f) or _under(d, f) for f in folders):
            folders.append(d)
    return {"base": base, "standardized": bool(base), "suggestion": suggestion,
            "mesh_dirs": mesh_dirs, "texture_dirs": tex_dirs,
            "mesh_files": meshes, "texture_files": textures,
            "folders": folders, "home": home, "stray_textures": stray,
            "external_dirs": sorted({_dirname(p) for p in external}),
            "external_files": external}


def folder_info(entry: "modeldb.ModelEntry") -> dict:
    return folder_info_of(modeldb.path_slots(entry), entry.name)


def folder_base(entry: "modeldb.ModelEntry") -> str:
    """:func:`folder_info`'s ``base``, from the paths the entry was parsed into.

    The list of every model asks this of a few thousand entries. The slots carry
    each path's place in the text, which means reading the text again, twice; that
    was most of the list's time and none of it is needed for the folder."""
    slots = [{"kind": "mesh", "value": mesh} for mesh, _dist in entry.lods]
    for t in entry.main_textures:
        slots += [{"kind": "texture", "value": t.texture}, {"kind": "normal", "value": t.normal}]
    return folder_info_of(slots, entry.name)["base"]


def folder_moves_of(info: dict, target: str) -> Dict[str, str]:
    """``old rel -> new rel`` for every mesh/texture that isn't already in place."""
    target = (target or "").replace("\\", "/").strip().strip("/")
    if not target:
        return {}
    if info["standardized"] and _same_dir(info["base"], target):
        return {}                      # already the layout asked for - touch nothing
    moves: Dict[str, str] = {}
    for p in info["mesh_files"]:
        new = f"{target}/{_basename(p)}"
        if not _same_dir(new, p):      # a case-only difference is the same file
            moves[p] = new
    for p in info["texture_files"]:
        new = f"{target}/{TEXTURE_SUBDIR}/{_basename(p)}"
        if not _same_dir(new, p):
            moves[p] = new
    return moves


def folder_moves(entry: "modeldb.ModelEntry", target: str) -> Dict[str, str]:
    return folder_moves_of(folder_info(entry), target)


def entries_using(mod: Mod, rels, skip=()) -> Dict[str, List[str]]:
    """``file rel -> other modeldb entries that reference it``."""
    wanted = set(rels)
    drop = {s.lower() for s in skip}
    out: Dict[str, List[str]] = {}
    for e in mod.modeldb.entries:
        if e.name.lower() in drop:
            continue
        for rel in wanted.intersection(set(e.mesh_files()) | set(e.texture_files())):
            out.setdefault(rel, []).append(e.name)
    return out


def model_folder_report(mod: Mod, entry_name: str, target: str = "") -> dict:
    """What moving an entry's files into ``target`` would do - the payload the
    editor's folder box needs *before* the user commits to it.
    """
    entry = mod.modeldb.by_name().get((entry_name or "").lower())
    if entry is None:
        return {"error": _i18n.msg("eng.edit.model_entry_not_found_in", "model entry '{entry_name}' not found in {name}", entry_name=entry_name, name=mod.name)}
    info = folder_info(entry)
    tgt = (target or "").strip() or info["suggestion"]
    rel_target = _rel_under_data(mod, tgt)
    out = dict(info, entry=entry.name, target=tgt,
               target_rel=rel_target or "", moves=[], shared=[], shared_entries=[],
               error="" if rel_target is not None else
                     f"'{tgt}' is outside the mod's data folder")
    if rel_target is None:
        return out
    moves = folder_moves(entry, rel_target)
    shared = entries_using(mod, moves.keys(), skip=[entry.name])
    out["moves"] = [{"old": o, "new": n, "missing": not (mod.data / o).is_file()}
                    for o, n in sorted(moves.items())]
    out["shared"] = [{"rel": rel, "entries": sorted(names)}
                     for rel, names in sorted(shared.items())]
    out["shared_entries"] = sorted({n for names in shared.values() for n in names})
    return out


def _plan_folder_move(plan: EditPlan, mod: Mod, entry: "modeldb.ModelEntry",
                      raw: str, me: ModelEdit) -> str:
    """Relocate the entry's mesh/texture files under ``me.move_dir`` and repoint
    the entry (and, with ``move_shared``, every other entry using those files).

    Reads the paths off ``raw`` rather than the entry as parsed from disk, and
    runs *after* the texture edits, so a file imported or repointed in the same
    save lands in the chosen folder too instead of escaping the move.
    """
    target = _rel_under_data(mod, me.move_dir)
    if target is None:
        plan.errors.append(_i18n.msg("eng.edit.is_outside_the_mods_data_folder", "'{move_dir}' is outside the mod's data folder", move_dir=me.move_dir))
        return raw
    slots = modeldb.path_slots_raw(raw, pad=entry.first_entry_pad)
    moves = folder_moves_of(folder_info_of(slots, entry.name), target)
    if not moves:
        return raw

    clashes = {}
    for old, new in moves.items():
        clashes.setdefault(new, []).append(old)
    for new, olds in clashes.items():
        if len(olds) > 1:
            plan.errors.append(
                _i18n.msg("eng.edit.different_files_would_both_become_data", "{name}: {olds_n} different files would both become data/{new} ({olds}) - rename one first", name=entry.name, olds_n=len(olds), new=new, olds=', '.join(sorted(olds))))
    if plan.errors:
        return raw

    shared = entries_using(mod, moves.keys(), skip=[entry.name])
    users = sorted({n for names in shared.values() for n in names})
    if users and not me.move_shared:
        plan.warnings.append(
            _i18n.msgN("eng.edit.other_model_entries_also_use_these", len(users),
                       "{count} other model entry ({users}{more}) also use these files - they keep pointing at the old location, so the old files are copied, not moved.",
                       "{count} other model entries ({users}{more}) also use these files - they keep pointing at the old location, so the old files are copied, not moved.",
                       users=', '.join(users[:4]), more='…' if len(users) > 4 else ''))

    raw = modeldb.rewrite_entry_paths(raw, moves, pad=entry.first_entry_pad)
    pending = {rel.lower() for _src, rel in plan.copies}
    for old, new in sorted(moves.items()):
        src = mod.data / old
        if not src.is_file():
            if old.lower() in pending:
                continue                      # imported this save: _follow_imports moves it
            plan.warnings.append(
                _i18n.msg("eng.edit.data_is_not_on_disk_now", "data/{old} is not on disk - '{name}' now points at data/{new}, put the file there yourself.", old=old, name=entry.name, new=new))
            continue
        if (mod.data / new).exists() and (mod.data / new).resolve() != src.resolve():
            plan.warnings.append(_i18n.msg("eng.edit.data_already_exists_and_will_be_2", "data/{new} already exists and will be overwritten (backed up first, so Undo restores it).", new=new))
        plan.copies.append((src, new))
        for pbr, pbr_new in zip(modeldb.pbr_beside(old), modeldb.pbr_beside(new)):
            if (mod.data / pbr).is_file():
                plan.copies.append((mod.data / pbr, pbr_new))
                if me.move_shared or old not in shared:
                    plan.deletes.append(pbr)
        if me.move_shared or old not in shared:
            plan.deletes.append(old)          # nothing references the old path any more
            plan.changes.append(f"move data/{old} -> data/{new}")
        else:
            plan.changes.append(f"copy data/{old} -> data/{new}")

    if me.move_shared and users:
        entries_by_name = mod.modeldb.by_name()
        for name in users:
            other = entries_by_name.get(name.lower())
            if other is None:
                continue
            base_raw = plan.entry_updates.get(other.name, other.raw)
            plan.entry_updates[other.name] = modeldb.rewrite_entry_paths(
                base_raw, moves, pad=other.first_entry_pad)
        plan.changes.append(
            f"{len(users)} other entr{'y' if len(users) == 1 else 'ies'} repointed "
            f"at data/{target}: {', '.join(users[:4])}{'…' if len(users) > 4 else ''}")
    plan.changes.append(f"{entry.name}: mesh + textures standardised under data/{target}")
    return raw


def _plan_gather(plan: EditPlan, mod: Mod, entry, raw: str) -> str:
    """98e: every texture outside ``<model folder>/textures`` copied into it.

    Copied, not moved: another entry may read the old file, and the copy left
    behind costs nothing. When a file of that name is already in ``textures/``
    the entry is pointed at it and nothing is written over it, because that is
    the one the form said the entry used and the one most likely edited.
    Shared attachment sets are not this model's files and are left alone, as
    the folder move leaves them.
    """
    pad = entry.first_entry_pad
    # the entry as it is on disk, as the folder move reads it: the boxes send
    # the paths as the page shows them, already in textures/, so the text has
    # lost the old ones by now. Anything typed into a box this save is added.
    info = folder_info(entry)
    home = info["home"]
    now = folder_info_of(modeldb.path_slots_raw(raw, pad=pad), entry.name)
    pending = {rel.lower() for _src, rel in plan.copies}
    moves: Dict[str, str] = {}
    for old in dict.fromkeys(info["stray_textures"] + now["stray_textures"]):
        new = f"{home}/{TEXTURE_SUBDIR}/{_basename(old)}"
        moves[old] = new
        if (mod.data / new).is_file() or new.lower() in pending:
            plan.changes.append(f"{entry.name}: {old} -> data/{new}, already there")
            continue
        src = mod.data / old
        if not src.is_file():
            plan.warnings.append(
                _i18n.msg("eng.edit.data_is_not_on_disk_now", "data/{old} is not on disk - '{name}' now points at data/{new}, put the file there yourself.", old=old, name=entry.name, new=new))
            continue
        plan.copies.append((src, new))
        plan.changes.append(f"copy data/{old} -> data/{new}")
    if moves:
        raw = modeldb.rewrite_entry_paths(raw, moves, pad=pad)
    return raw


def _follow_imports(plan: EditPlan, mod: Mod, raw: str, pad: bool,
                    imported: List[str]) -> None:
    """Land each imported file where the entry points at it after a folder move.

    An import is queued for the folder it was picked in, and the move then
    repoints the entry at the new folder. The move cannot carry the file across
    (it is not on disk yet), so without this the copy lands in the old folder
    while the modeldb names the new one: the game finds no texture. Reported as
    "imported a texture, the mod does not contain it".
    """
    values = {s["value"] for s in modeldb.path_slots_raw(raw, pad=pad) if s["value"]}
    lowered = {v.lower() for v in values}
    for rel in imported:
        if rel.lower() in lowered:
            continue                          # still pointed at where it lands
        name = _basename(rel).lower()
        dest = sorted({v for v in values if _basename(v).lower() == name
                       and not (mod.data / v).exists()})
        if len(dest) != 1:
            continue
        for k, (src, r) in enumerate(plan.copies):
            if r == rel:
                plan.copies[k] = (src, dest[0])
        plan.changes = [c.replace(f"-> data/{rel}", f"-> data/{dest[0]}")
                        if c == f"copy {_basename(rel)} -> data/{rel}" else c
                        for c in plan.changes]


def _texture_index_map(raw: str, pad: bool, defaults: Dict[str, str],
                       faction_paths: Dict[str, Dict[str, str]]) -> Dict[int, str]:
    """Span index -> new path for the default/per-faction texture values.

    Addressed by faction + kind and resolved against the raw text *as it is now*,
    so this stays correct after faction records have been added or removed.
    """
    out: Dict[int, str] = {}
    for slot in modeldb.path_slots_raw(raw, pad=pad):
        key = TEXTURE_KINDS.get((slot["group"], slot["kind"]))
        if not key:
            continue
        value = (faction_paths.get(slot["faction"]) or {}).get(key, defaults.get(key))
        if value and value != slot["value"]:
            out[slot["i"]] = value
    return out


def _raw_entry(plan: "EditPlan", entry, me: ModelEdit) -> str:
    """The entry text a plan starts from: the modeldb's, or Code View's.

    Hand-edited text is read back before it is trusted, by the same reader the
    file parser uses. A modeldb entry is length-prefixed, so a bad edit is not a
    typo in one line - the reader desyncs and everything after it is garbage -
    which is why this refuses rather than writing something it could not read.
    Renaming the entry in the text is left to the rename box, which is the only
    path that chases the name through the EDU.
    """
    if not me.raw_entry:
        return entry.raw
    from . import codeview
    ctx = {"pad": entry.first_entry_pad, "base": entry.raw}
    try:
        doc = codeview.parse("bmdb", me.raw_entry, ctx)
    except codeview.CodeViewError as e:
        plan.errors.append(_i18n.msg("eng.edit.the_edited_text_isnt_a_valid_2", "{name}: the edited text isn't a valid modeldb entry: {message}", name=entry.name, message=e.message))
        return entry.raw
    if doc.ident != entry.name and not me.new_name:
        plan.errors.append(
            _i18n.msg("eng.edit.the_text_renames_the_entry_to", "the text renames the entry to '{ident}' - use the rename box so the units pointing at it follow.", ident=doc.ident))
        return entry.raw
    if me.raw_entry != entry.raw:
        plan.changes.append(f"{entry.name}: entry edited as text")
    return me.raw_entry


def _plan_animations(plan: EditPlan, mod: Mod, entry, me: ModelEdit) -> None:
    """Refuse what the game cannot load, and warn about a skeleton the mod's
    animation packs have not got (a model asking for one takes the game down
    the moment it is drawn)."""
    if len(me.animations) != len(entry.animations):
        plan.errors.append(_i18n.msg(
            "eng.edit.animation_record_count_changed",
            "{name}: the entry has {have} animation record(s) and {got} were sent; "
            "records can be changed here, not added or removed",
            name=entry.name, have=len(entry.animations), got=len(me.animations)))
        return
    named = {s.lower() for s in mod.modeldb.all_skeletons()}
    spelled: Dict[str, str] = {}   # lower-cased -> the pack's own spelling
    try:
        from . import animpack
        ks = animpack.known_skeletons(mod.data, mod.modeldb)
        packs, _whose = animpack.packs_for(mod.data)
        if packs is not None and packs.skels is not None:
            spelled = {x.name.lower(): x.name for x in packs.skels.entries if x.name}
    except Exception:  # noqa: BLE001 - the pack list is a nicety, not a gate
        ks = ()

    def known(sk: str) -> bool:
        return sk.lower() in named or sk in ks
    for a in me.animations:
        if a["mount_type"] not in MOUNT_TYPES:
            plan.errors.append(_i18n.msg(
                "eng.edit.unknown_mount_type",
                "{name}: '{mount}' is not a mount type (none, horse, camel or elephant)",
                name=entry.name, mount=a["mount_type"]))
        if not a["primary"]:
            plan.errors.append(_i18n.msg(
                "eng.edit.animation_needs_a_primary_skeleton",
                "{name}: every animation record needs a primary skeleton",
                name=entry.name))
        for sk in (a["primary"], a["secondary"]):
            if sk and not known(sk):
                plan.warnings.append(_i18n.msg(
                    "eng.edit.skeleton_not_in_this_mod",
                    "{name}: no entry in this mod uses the skeleton '{skeleton}' and it was "
                    "not found in its animation packs - check the spelling, or the unit "
                    "will crash the game when it is drawn",
                    name=entry.name, skeleton=sk))
            elif sk and spelled.get(sk.lower(), sk) != sk:
                plan.warnings.append(_i18n.msg(
                    "eng.edit.skeleton_case_differs",
                    "{name}: the animation pack spells the skeleton '{spelled}', not "
                    "'{skeleton}' - the game matches the exact name, so the unit will "
                    "show as missing its skeleton",
                    name=entry.name, skeleton=sk, spelled=spelled[sk.lower()]))


def _plan_model_edit(plan: EditPlan, mod: Mod, me: ModelEdit,
                     entries: Dict[str, "modeldb.ModelEntry"], taken: set) -> None:
    """Apply one entry's edits, in the only order that keeps them all meaningful.

    Indexed paths first (they were captured against the entry as it is on disk),
    then the faction records - which renumber every texture span - then the
    by-faction texture values, re-derived from the text at that point. The folder
    move comes last and re-reads every path again, so it owns the final layout
    instead of being undone by a path the browser captured before it.
    """
    entry = entries.get(me.entry)
    if entry is None:
        plan.errors.append(_i18n.msg("eng.edit.model_entry_not_found_in_this", "model entry '{entry}' not found in this mod's modeldb", entry=me.entry))
        return
    pad = entry.first_entry_pad
    raw = _raw_entry(plan, entry, me)

    # ---- indexed slots (LOD meshes) + any file imported onto one of them ----
    paths = dict(me.paths)
    for cp in me.copies:
        src = Path(str(cp.get("src") or ""))
        idx = int(cp.get("i", -1))
        rel = _plan_file_copy(plan, mod, src, cp.get("dest_dir") or me_dest_dir(me, idx))
        if rel:
            paths[idx] = rel
    if paths:
        raw = modeldb.rewrite_paths_indexed(raw, paths, pad=pad)
        for i, v in sorted(paths.items()):
            plan.changes.append(f"{entry.name}: path #{i} -> {v}")
    # files brought in for the default / per-faction texture boxes: copied here,
    # pointed at by the path values below
    imported: List[str] = []
    for imp in me.imports:
        rel = _plan_file_copy(plan, mod, Path(str(imp.get("src") or "")),
                              str(imp.get("dest_dir") or ""))
        if rel:
            imported.append(rel)

    # ---- faction (ownership) texture records ----
    if me.factions is not None:
        wanted = [f for f in dict.fromkeys(me.factions) if f]
        current = [t.faction for t in entry.main_textures]
        if not wanted:
            plan.errors.append(
                _i18n.msg("eng.edit.a_battle_model_needs_at_least", "{name}: a battle model needs at least one faction texture record - the game can't draw a unit with none.", name=entry.name))
        elif wanted != current:
            raw = modeldb.set_texture_factions(raw, wanted, pad=pad)
            added = [f for f in wanted if f not in current]
            dropped = [f for f in current if f not in wanted]
            if added:
                plan.changes.append(
                    f"{entry.name}: faction skin(s) added: {', '.join(added)} "
                    "(cloned from an existing record)")
            if dropped:
                plan.changes.append(f"{entry.name}: faction skin(s) removed: "
                                    f"{', '.join(dropped)}")
                using = [u.type for u in mod.edu.units
                         if entry.name in u.model_names()
                         and set(u.ownership) & set(dropped)]
                if using:
                    plan.warnings.append(
                        _i18n.msg("eng.edit.still_own_those_units_lose_their", "{name}: {dropped} still own {using}{x} - those units lose their skin unless you change their ownership too.", name=entry.name, dropped=', '.join(dropped[:4]), using=', '.join(using[:3]), x='…' if len(using) > 3 else ''))
            if not added and not dropped:
                plan.changes.append(f"{entry.name}: faction skins reordered")

    # ---- default + per-faction texture paths ----
    if me.defaults or me.faction_paths:
        index_map = _texture_index_map(raw, pad, me.defaults, me.faction_paths)
        if index_map:
            # report the factions/kinds that really move, not everything the
            # browser sent - most of what it sends is the entry's own values
            slots = {s["i"]: s for s in modeldb.path_slots_raw(raw, pad=pad)}
            touched: Dict[str, set] = {}
            for i in index_map:
                s = slots.get(i)
                if s:
                    touched.setdefault(s["faction"], set()).add(
                        TEXTURE_KINDS[(s["group"], s["kind"])])
            raw = modeldb.rewrite_paths_indexed(raw, index_map, pad=pad)
            for fac in sorted(touched):
                plan.changes.append(
                    f"{entry.name}: {fac} {', '.join(sorted(touched[fac]))} repointed")

    # ---- animation records: which skeletons the entry is animated with ----
    if me.animations:
        _plan_animations(plan, mod, entry, me)
        anims = [modeldb.Animation(a["mount_type"] or "none", a["primary"], a["secondary"])
                 for a in me.animations]
        new_raw = modeldb.rewrite_animations(raw, anims, pad=pad)
        if new_raw != raw:
            raw = new_raw
            for i, (a, old) in enumerate(zip(anims, entry.animations)):
                if (a.mount_type, a.primary_skeleton, a.secondary_skeleton) != \
                        (old.mount_type, old.primary_skeleton, old.secondary_skeleton):
                    plan.changes.append(
                        f"{entry.name}: animation #{i + 1} -> {a.mount_type}: "
                        f"{a.primary_skeleton or '-'} / {a.secondary_skeleton or '-'}")

    # ---- one folder for the mesh + textures (last: it owns every path) ----
    if me.move_dir:
        raw = _plan_folder_move(plan, mod, entry, raw, me)
        _follow_imports(plan, mod, raw, pad, imported)
    elif me.gather:
        raw = _plan_gather(plan, mod, entry, raw)

    # ---- rename (EDU refs follow, mod-wide) ----
    new_name = me.new_name.strip().lower()
    if new_name and new_name != entry.name:
        if " " in new_name:
            plan.errors.append(_i18n.msg("eng.edit.model_entry_names_cannot_contain_spaces_2", "'{new_name}': model entry names cannot contain spaces", new_name=new_name))
        elif new_name in entries or new_name in taken:
            plan.errors.append(_i18n.msg("eng.edit.a_model_entry_called_already_exists", "a model entry called '{new_name}' already exists", new_name=new_name))
        else:
            raw = modeldb.rename_entry_raw(raw, new_name)
            plan.entry_renames[entry.name] = new_name
            taken.add(new_name)
            plan.changes.append(f"model entry '{entry.name}' renamed to '{new_name}'")

    if raw != entry.raw:
        plan.entry_updates[entry.name] = raw


def _texture_dir_of(dest_dir: str) -> str:
    """``<dest_dir>/textures``, unless the folder given already is one."""
    d = (dest_dir or "").replace("\\", "/").strip().rstrip("/")
    if not d or d.lower() == TEXTURE_SUBDIR or d.lower().endswith("/" + TEXTURE_SUBDIR):
        return d
    return f"{d}/{TEXTURE_SUBDIR}"


def _mod_factions(mod: Mod) -> List[str]:
    """The factions the mod has (descr_sm_factions), [] when it will not read."""
    try:
        return list(mod.faction_cultures or {})
    except Exception:
        return []


def _plan_new_model(plan: EditPlan, mod: Mod, nm: NewModel,
                    entries: Dict[str, "modeldb.ModelEntry"], taken: set) -> None:
    """Clone an existing entry into a new one pointing at imported files."""
    if not nm.name:
        plan.errors.append(_i18n.msg("eng.edit.the_new_model_entry_needs_a", "the new model entry needs a name"))
        return
    if " " in nm.name:
        plan.errors.append(_i18n.msg("eng.edit.model_entry_names_cannot_contain_spaces", "'{name}': model entry names cannot contain spaces", name=nm.name))
        return
    if nm.raw_entry:
        _plan_raw_model(plan, mod, nm, entries, taken)
        return
    # ``replace``: put it in place of the mod's entry of that name, once
    overwrite = nm.replace and nm.name in entries and nm.name not in plan.entry_updates
    if (nm.name in entries or nm.name in taken) and not overwrite:
        plan.errors.append(_i18n.msg("eng.edit.a_model_entry_with_that_name", "'{name}': a model entry with that name already exists", name=nm.name))
        return
    if overwrite and entries[nm.name].first_entry_pad:
        plan.errors.append(pad_entry_kept(nm.name))
        return
    clone = entries.get(nm.clone_from)
    if clone is None:
        plan.errors.append(_i18n.msg("eng.edit.entry_to_clone_from_not_found", "'{name}': entry to clone from ('{clone_from}') not found", name=nm.name, clone_from=nm.clone_from))
        return

    # 2026-12-09: a faction with a sheet of its own that the clone has no
    # record for (a general's model lists its one faction, a horse its
    # riders') is given one, so the sheet is worn - a faction the mod has, or
    # merc and slave, which every mod's models may carry
    base_raw = clone.raw
    real = {f.lower() for f in _mod_factions(mod)} | {"merc", "slave"}
    have0 = {s["faction"].lower() for s in modeldb.path_slots(clone) if s["faction"]}
    added_recs = sorted(f for f in nm.faction_textures if f not in have0 and f in real)
    if added_recs:
        base_raw = modeldb.add_texture_factions(base_raw, added_recs, pad=clone.first_entry_pad)
    index_map: Dict[int, str] = {}

    # 98e: the meshes in the folder, the textures in its textures/, as the form
    # says. Every texture used to land beside the mesh, and an entry made that
    # way was where the stray copies a player found had come from.
    tex_dir = nm.texture_dir or _texture_dir_of(nm.dest_dir)
    att_dir = nm.attach_dir or tex_dir

    def sheet(src: str, folder: str) -> Optional[str]:
        return _plan_file_copy(plan, mod, Path(src), folder, nm.rename.get(src, "")) if src else None
    mesh_rel = _plan_file_copy(plan, mod, Path(nm.mesh_src), nm.dest_dir) if nm.mesh_src else None
    tex_rel = sheet(nm.texture_src, tex_dir)
    norm_rel = sheet(nm.normal_src, tex_dir)
    spr_rel = _plan_file_copy(plan, mod, Path(nm.sprite_src), nm.dest_dir) if nm.sprite_src else None
    att_tex_rel = sheet(nm.attach_texture_src, att_dir)
    att_norm_rel = sheet(nm.attach_normal_src, att_dir)

    # 95k: an attachment sheet needs records to sit in. A clone with none (every
    # horse) is given one per faction - before the paths are written, so a
    # faction with an attachment sheet of its own (2026-12-09) points at it
    att_records = bool(att_tex_rel) and not any(
        s["group"] == "attach" for s in modeldb.path_slots_raw(base_raw, pad=clone.first_entry_pad))
    if att_records:
        base_raw = modeldb.add_attach_records(base_raw, att_tex_rel, att_norm_rel or norm_rel or att_tex_rel,
                                              pad=clone.first_entry_pad)
        plan.changes.append(f"'{nm.name}': attachment records added for its attachment sheet "
                            f"('{clone.name}' has none)")
    slots = modeldb.path_slots_raw(base_raw, pad=clone.first_entry_pad)

    # each faction with a sheet of its own: its files copied once each, and a
    # sheet it shares with the entry's own slots not copied again
    copied: Dict[str, Optional[str]] = {src: rel for src, rel in (
        (nm.texture_src, tex_rel), (nm.normal_src, norm_rel),
        (nm.attach_texture_src, att_tex_rel), (nm.attach_normal_src, att_norm_rel)) if src and rel}

    def copy_once(slot: str, src: str) -> Optional[str]:
        if src not in copied:
            copied[src] = sheet(src, att_dir if slot.startswith("attach") else tex_dir)
        return copied[src]
    fac_rel = {f: {k: copy_once(k, v) for k, v in t.items()} for f, t in nm.faction_textures.items()}
    if fac_rel:
        have = {s["faction"].lower() for s in slots if s["faction"]}
        if any(s["group"] == "attach" for s in slots) is False and any(
                t.get("attach_texture_src") for t in nm.faction_textures.values()):
            plan.warnings.append(_i18n.msg(
                "eng.edit.faction_attach_needs_records",
                "'{name}': the faction sheets' attachment halves are not used, because '{clone}' has no attachment records.",
                name=nm.name, clone=nm.clone_from))
        absent = sorted(f for f in fac_rel if f not in have)
        if added_recs:
            plan.changes.append(f"'{nm.name}': texture records added for {', '.join(added_recs)}, "
                                f"which '{clone.name}' does not list, so their sheets are worn")
        if absent:
            plan.warnings.append(_i18n.msg(
                "eng.edit.faction_sheet_no_record",
                "'{name}': {factions} have a sheet of their own, but '{clone}' has no record for them, so the game will not use it.",
                name=nm.name, factions=", ".join(absent), clone=nm.clone_from))
        plan.changes.append(f"'{nm.name}': {len(fac_rel)} faction(s) wear a sheet of their own: "
                            + ", ".join(sorted(fac_rel)))

    if mesh_rel:
        meshes = [s for s in slots if s["kind"] == "mesh"]
        for k, s in enumerate(meshes):
            if k == 0 or nm.mesh_all_lods:
                index_map[s["i"]] = mesh_rel
    for s in slots:
        own = fac_rel.get((s["faction"] or "").lower())
        if own:
            key = {("main", "texture"): "texture_src", ("main", "normal"): "normal_src",
                   ("attach", "texture"): "attach_texture_src",
                   ("attach", "normal"): "attach_normal_src"}.get((s["group"], s["kind"]))
            if key and own.get(key):
                index_map[s["i"]] = own[key]
                continue
        if s["group"] == "attach":
            # the attachment's OWN imported files win; `apply_to_attach` then
            # lets the main texture stand in for whichever of them was not
            # given one. An attachment record's sprite is the bare "0" meaning
            # "no sprite", so no sprite is ever written into one.
            if s["kind"] == "texture" and att_tex_rel:
                index_map[s["i"]] = att_tex_rel
            elif s["kind"] == "normal" and att_norm_rel:
                index_map[s["i"]] = att_norm_rel
            elif nm.apply_to_attach:
                if s["kind"] == "texture" and tex_rel:
                    index_map[s["i"]] = tex_rel
                elif s["kind"] == "normal" and norm_rel:
                    index_map[s["i"]] = norm_rel
            continue
        if s["kind"] == "texture" and tex_rel:
            index_map[s["i"]] = tex_rel
        elif s["kind"] == "normal" and norm_rel:
            index_map[s["i"]] = norm_rel
        elif s["kind"] == "sprite" and spr_rel:
            index_map[s["i"]] = spr_rel

    raw = modeldb.rename_entry_raw(base_raw, nm.name)
    raw = modeldb.rewrite_paths_indexed(raw, index_map, pad=clone.first_entry_pad)
    if nm.skeletons:
        anims = [modeldb.Animation(a.mount_type or "none",
                                   nm.skeletons.get((a.primary_skeleton or "").lower(), a.primary_skeleton or ""),
                                   nm.skeletons.get((a.secondary_skeleton or "").lower(), a.secondary_skeleton or ""))
                 for a in clone.animations]
        raw = modeldb.rewrite_animations(raw, anims, pad=clone.first_entry_pad)
        plan.changes.append(f"'{nm.name}': plays " + ", ".join(sorted(set(nm.skeletons.values()))))
    if overwrite:
        plan.entry_updates[nm.name] = raw
        plan.changes.append(f"model entry '{nm.name}' replaced by a clone of '{clone.name}'")
    else:
        plan.new_entries.append((nm.name, raw, clone.first_entry_pad))
    taken.add(nm.name)
    facs = clone.factions()
    plan.changes.append(
        f"new model entry '{nm.name}' cloned from '{clone.name}' "
        f"({len(clone.lods)} LOD(s), {len(facs)} faction skin(s): {', '.join(facs[:6])}"
        f"{'…' if len(facs) > 6 else ''}; sprites, ownership and animations kept)")
    if not mesh_rel and not tex_rel and not att_tex_rel:
        plan.warnings.append(
            _i18n.msg("eng.edit.points_at_exactly_the_same_files", "'{name}' points at exactly the same files as '{name2}' - give it a mesh and/or a texture to make it a different model.", name=nm.name, name2=clone.name))
    for skel in dict.fromkeys(clone.skeletons()):
        if skel and skel not in mod.modeldb.all_skeletons():
            plan.warnings.append(_i18n.msg("eng.edit.animation_is_not_in_this_mods", "animation '{skel}' is not in this mod's modeldb", skel=skel))


def _plan_raw_model(plan: EditPlan, mod: Mod, nm: NewModel,
                    entries: Dict[str, "modeldb.ModelEntry"], taken: set) -> None:
    """A new entry from its own text, its files copied where it names them."""
    # ``taken`` holds the mod's names as well as this plan's
    exists = nm.name in entries
    if (exists and (not nm.replace or nm.name in plan.entry_updates)) or (not exists and nm.name in taken):
        plan.errors.append(_i18n.msg("eng.edit.a_model_entry_with_that_name", "'{name}': a model entry with that name already exists", name=nm.name))
        return
    if nm.replace and nm.name in entries and entries[nm.name].first_entry_pad:
        plan.errors.append(pad_entry_kept(nm.name))
        return
    # an entry in a modeldb starts on a line of its own
    raw = "\n" + nm.raw_entry.replace("\r\n", "\n").strip()
    try:
        e = modeldb.parse_entry_text(raw)
    except ValueError as err:
        plan.errors.append(_i18n.msg("eng.edit.entry_text_unreadable", "'{name}': the entry's text does not read as a modeldb entry ({why})", name=nm.name, why=err))
        return
    if e.name.lower() != nm.name:
        raw = modeldb.rename_entry_raw(raw, nm.name)
    for rel, src in nm.files.items():
        rel_dir, _sep, fname = rel.replace("\\", "/").rpartition("/")
        got = _plan_file_copy(plan, mod, Path(src), rel_dir)
        if got is not None and Path(src).name != fname:
            plan.errors.append(_i18n.msg("eng.edit.copy_name_differs", "'{name}': {src} cannot be copied as {rel}", name=nm.name, src=src, rel=rel))
    taken.add(nm.name)
    facs = e.factions()
    if nm.replace and nm.name in entries:
        plan.entry_updates[nm.name] = raw
        plan.changes.append(f"model entry '{nm.name}' replaced by the one given "
                            f"({len(e.lods)} LOD(s), {len(facs)} faction skin(s))")
    else:
        plan.new_entries.append((nm.name, raw, False))
        plan.changes.append(f"new model entry '{nm.name}' as given "
                            f"({len(e.lods)} LOD(s), {len(facs)} faction skin(s): {', '.join(facs[:6])}"
                            f"{'…' if len(facs) > 6 else ''})")
    for skel in dict.fromkeys(e.skeletons()):
        if skel and skel not in mod.modeldb.all_skeletons():
            plan.warnings.append(_i18n.msg("eng.edit.animation_is_not_in_this_mods", "animation '{skel}' is not in this mod's modeldb", skel=skel))


def _plan_delete(plan: EditPlan, unit) -> EditPlan:
    mod, opts = plan.mod, plan.request.delete_options
    if opts.faction:
        return _plan_delete_faction(plan, unit, opts.faction)
    kept = [u for u in mod.edu.units if u.type != unit.type]
    _take_split(plan, eop.compose(mod, kept))
    plan.changes.append(
        f"unit '{unit.type}' removed from "
        + (f"its EOP file ({eop.rel_to_root(mod, unit.eop_file)})" if unit.is_eop
           else "export_descr_unit.txt"))

    # Everything else that names it: a recruit line, an army's or a garrison's
    # unit line, a mercenary pool's, a rebel faction's. Left in, they name a
    # unit that no longer exists - a campaign whose starting army names one
    # does not load. Taken out with the unit, one Undo for all of it; what
    # cannot be cut safely (a script, the voice bank) is listed instead.
    if opts.remove_refs:
        gone = unitrefs.remove_refs(mod, unit.type, [u.type for u in mod.edu.units])
        plan.ref_texts.update(gone.texts)
        plan.ref_counts = gone.counts()
        if gone.removed:
            plan.changes.append(
                f"{len(gone.removed)} line(s) naming '{unit.type}' removed from "
                + ", ".join(f"{f} ({n})" for f, n in gone.counts()[:5])
                + ("…" if len(gone.counts()) > 5 else ""))
        for r in gone.alone[:5]:
            plan.warnings.append(_i18n.msg(
                "eng.edit.delete_left_an_army_empty",
                "{where}: that army or garrison had only this unit, and is left with none - give it another unit, or the game may refuse the campaign",
                where=r.label()))
        if gone.kept:
            plan.warnings.append(_i18n.msg(
                "eng.edit.delete_still_named",
                "{n} other place(s) still name '{unit}' and were left alone (a script or a list that cannot be cut safely) - check them by hand: {spots}{more}",
                n=len(gone.kept), unit=unit.type, spots=", ".join(r.label() for r in gone.kept[:5]),
                more="…" if len(gone.kept) > 5 else ""))

    others_same_dict = [u.type for u in kept if u.dictionary == unit.dictionary]
    if opts.remove_loc:
        if others_same_dict:
            plan.warnings.append(
                _i18n.msg("eng.edit.text_entry_kept_still_used_by", "text entry '{dictionary}' kept - still used by {others_same_dict}", dictionary=unit.dictionary, others_same_dict=', '.join(others_same_dict[:3])))
        else:
            text, loc_read_as = localization.read_for_edit(mod.export_units_path, mod)
            plan.loc_text = localization.remove_record(text, unit.dictionary)
            _settle_loc_encoding(plan, mod.export_units_path, plan.loc_text,
                                 loc_read_as)
            plan.changes.append(f"text entry '{unit.dictionary}' removed")

    users = _model_users(mod, skip_unit=unit.type)
    # the unit's mount goes with it when no other unit rides it: every block
    # of that type (a transfer run twice used to append it twice, and the
    # game draws such a mount invisible), and its model with it unless
    # something else still uses that
    mount = (getattr(unit, "mount", "") or "").strip()
    if opts.remove_models and mount and not any(
            (getattr(u, "mount", "") or "").strip().lower() == mount.lower()
            for u in mod.edu.units if u.type != unit.type):
        mf = mod.mount_file
        gone = [m for m in mf.mounts if m.type.lower() == mount.lower()]
        if gone:
            mf.mounts = [m for m in mf.mounts if m.type.lower() != mount.lower()]
            plan.mount_text = mf.to_text()
            plan.changes.append(f"mount '{mount}' removed from descr_mount.txt"
                                + (f" ({len(gone)} copies)" if len(gone) > 1 else ""))
            for k in [e.lower() for m in gone for e in m.entries()]:
                if k in users:
                    users[k] = [x for x in users[k] if x.lower() != f"mount:{mount.lower()}"]
                    if not users[k]:
                        del users[k]
            extra = [e for m in gone for e in m.entries() if e.lower() not in users]
        else:
            extra = []
    else:
        extra = []
    entries = mod.modeldb.by_name()
    orphans = [m.lower() for m in list(unit.model_names()) + extra if m.lower() not in users]
    orphans = list(dict.fromkeys(orphans))
    shared = [m for m in unit.model_names() if m.lower() in users]
    if opts.remove_models:
        for name in orphans:
            entry = entries.get(name)
            if entry is None:
                continue
            if entry.first_entry_pad:
                plan.warnings.append(pad_entry_kept(name))
                continue
            plan.entry_deletes.append(name)
            plan.changes.append(f"model entry '{name}' removed (no other unit uses it)")
            if opts.remove_assets:
                for rel in entry.mesh_files() + entry.texture_files():
                    if (mod.data / rel).exists() and not _asset_shared(mod, rel, orphans):
                        plan.deletes.append(rel)
                        plan.changes.append(f"deleted data/{rel}")
    elif orphans:
        plan.warnings.append(
            _i18n.msg("eng.edit.model_entry_entries_are_now_unused", "{orphans_n} model entry/entries are now unused: {orphans}{x}", orphans_n=len(orphans), orphans=', '.join(orphans[:4]), x='…' if len(orphans) > 4 else ''))
    if shared:
        plan.warnings.append(
            _i18n.msg("eng.edit.kept_model_s_still_used_elsewhere", "kept model(s) still used elsewhere: {shared}", shared=', '.join(sorted(set(shared))[:4])))

    if opts.remove_icons:
        for rel in [r for a, r, _kind in _unit_icon_files(mod, unit.dictionary) if a == mod.data / r]:
            if others_same_dict:
                break
            plan.deletes.append(rel)
            plan.changes.append(f"deleted data/{rel}")
    return plan


_OWNER_LINE = re.compile(r"^(?P<head>\s*(?:ownership|era\s+\d+)\s+)(?P<body>[^;\r\n]*?)(?P<tail>\s*(?:;.*)?\r?)$",
                         re.I)


def _plan_delete_faction(plan: EditPlan, unit, faction: str) -> EditPlan:
    """Take the unit away from one faction; every other owner keeps it.

    The faction leaves the block's ``ownership`` line and every ``era`` line
    (an era line it was alone on goes), then its own recruitment and its own
    armies leave the other files (:func:`unitrefs.remove_for_faction`), and,
    with the icons box, its own card and info card. The text entry, the models
    and everything that belongs to no faction stay: other factions still use them.
    """
    mod, opts = plan.mod, plan.request.delete_options
    owners = [f.lower() for f in unit.ownership]
    if faction not in owners:
        plan.errors.append(_i18n.msg("eng.edit.delete_faction_not_owner", "{faction} does not own '{unit}', so there is nothing to take away from it", faction=faction, unit=unit.type))
        return plan
    if not [f for f in owners if f != faction]:
        plan.errors.append(_i18n.msg("eng.edit.delete_faction_only_owner", "{faction} is the only faction that owns '{unit}' - choose Every faction to delete the unit", faction=faction, unit=unit.type))
        return plan

    out = []
    for line in unit.raw.split("\n"):
        m = _OWNER_LINE.match(line)
        if m:
            names = [n.strip() for n in m.group("body").split(",") if n.strip()]
            kept = [n for n in names if n.lower() != faction]
            if len(kept) != len(names):
                if not kept:
                    continue
                line = m.group("head") + ", ".join(kept) + m.group("tail")
        out.append(line)
    _take_split(plan, _replace_block(mod, unit, "\n".join(out)))
    plan.changes.append(f"{faction} removed from the ownership and era lines of '{unit.type}'")

    if opts.remove_refs:
        gone = unitrefs.remove_for_faction(mod, unit.type, faction, [u.type for u in mod.edu.units])
        plan.ref_texts.update(gone.texts)
        plan.ref_counts = gone.counts()
        if gone.removed or gone.edited:
            plan.changes.append(
                f"{len(gone.removed) + len(gone.edited)} line(s) giving '{unit.type}' to {faction} changed in "
                + ", ".join(f"{f} ({n})" for f, n in gone.counts()[:5])
                + ("…" if len(gone.counts()) > 5 else ""))
        for r in gone.alone[:5]:
            plan.warnings.append(_i18n.msg(
                "eng.edit.delete_left_an_army_empty",
                "{where}: that army or garrison had only this unit, and is left with none - give it another unit, or the game may refuse the campaign",
                where=r.label()))
        if gone.left:
            plan.warnings.append(_i18n.msg(
                "eng.edit.delete_faction_left_lines",
                "{n} recruit line(s) do not name {faction} in a factions list (a culture, a not, an or) and were left - the ownership line already stops {faction} recruiting it: {spots}{more}",
                n=len(gone.left), faction=faction, spots=", ".join(r.label() for r in gone.left[:5]),
                more="…" if len(gone.left) > 5 else ""))
        if gone.kept:
            plan.warnings.append(_i18n.msg(
                "eng.edit.delete_still_named",
                "{n} other place(s) still name '{unit}' and were left alone (a script or a list that cannot be cut safely) - check them by hand: {spots}{more}",
                n=len(gone.kept), unit=unit.type, spots=", ".join(r.label() for r in gone.kept[:5]),
                more="…" if len(gone.kept) > 5 else ""))

    if opts.remove_icons:
        for rel in [r for a, r, _kind in _unit_icon_files(mod, unit.dictionary) if a == mod.data / r]:
            if rel.lower().split("/")[-2] == faction:
                plan.deletes.append(rel)
                plan.changes.append(f"deleted data/{rel}")
    return plan


def _asset_shared(mod: Mod, rel: str, ignoring: List[str]) -> bool:
    """True when a mesh/texture is referenced by a modeldb entry we are keeping."""
    drop = {n.lower() for n in ignoring}
    for e in mod.modeldb.entries:
        if e.name.lower() in drop:
            continue
        if rel in e.mesh_files() or rel in e.texture_files():
            return True
    return False


def _replace_block(mod: Mod, unit, new_block: str,
                   model_map: Optional[Dict[str, str]] = None) -> "eop.Split":
    """The mod's unit files with this unit's block swapped in place.

    In place, not appended: an edit must leave every other byte of the file
    (including the unit's position in it) untouched. ``model_map`` (a modeldb
    entry rename) is additionally applied to every *other* unit's block - a
    rename that only fixed the edited unit would leave every other unit of that
    model pointing at a name the modeldb no longer has.

    A :class:`~unittransfer.eop.Split` rather than one string, because "the unit
    files" is the EDU *and* every M2TWEOP unit file: the edited unit may live in
    one of those, and a model rename reaches units in both. Files that did not
    change are absent from the result, so an EOP-only edit leaves ``main`` empty
    and export_descr_unit.txt untouched.
    """
    units = []
    for u in mod.edu.units:
        if u.type == unit.type:
            units.append(u if new_block == u.raw else _dc_replace(u, raw=new_block))
        elif model_map:
            raw = edu_mod.rewrite_block(u.raw, model_map=model_map)
            units.append(u if raw == u.raw else _dc_replace(u, raw=raw))
        else:
            units.append(u)
    return eop.compose(mod, units)


def _take_split(plan: EditPlan, split: "eop.Split") -> None:
    """Move a compose result onto the plan (each field keeps its "" = unchanged)."""
    plan.edu_text = split.main
    plan.eop_texts = dict(split.files)
    plan.eop_removes = list(split.removed)
    for key in split.files:
        plan.changes.append(f"EOP unit file rewritten: {eop.rel_to_root(plan.mod, key)}")
    for key in split.removed:
        plan.changes.append(f"EOP unit file removed: {eop.rel_to_root(plan.mod, key)}")


# ---------------------------------------------------------------------------
# apply


def _modeldb_text(plan: EditPlan) -> str:
    """Rebuild battle_models.modeldb with the plan's entry edits applied."""
    db = plan.mod.modeldb
    drop = {n.lower() for n in plan.entry_deletes}
    original = list(db.entries)
    rebuilt: List[modeldb.ModelEntry] = []
    for e in original:
        if e.name.lower() in drop:
            continue
        raw = plan.entry_updates.get(e.name)
        if raw is None:
            rebuilt.append(e)
            continue
        new_name = plan.entry_renames.get(e.name, e.name)
        rebuilt.append(modeldb.ModelEntry(
            name=new_name, scale=e.scale, lods=e.lods, main_textures=e.main_textures,
            attach_textures=e.attach_textures, animations=e.animations,
            torch_index=e.torch_index, torch=e.torch, raw=raw,
            first_entry_pad=e.first_entry_pad))
    for name, raw, pad in plan.new_entries:
        rebuilt.append(modeldb.ModelEntry(
            name=name, scale=1.0, lods=[], main_textures=[], attach_textures=[],
            animations=[], torch_index=0, torch=[], raw=raw, first_entry_pad=pad))
    try:
        db.entries = rebuilt
        return db.to_text()
    finally:
        db.entries = original          # keep the cached parse pristine


def apply_edit(plan: EditPlan) -> Dict:
    """Write the plan into the mod, with per-file backups and a log record."""
    if plan.errors:
        raise ValueError(_i18n.msg("eng.edit.cannot_apply", "cannot apply: {why}",
                                   why="; ".join(plan.errors)))
    mod = plan.mod
    tid = config.new_transfer_id()
    backup_root = config.backup_root_for(tid)
    manifest: Dict[str, List[str]] = {"backed_up": [], "created": []}

    fingerprint(mod)
    log.info("%s id=%s in %s - %s", "BMDB  " if not plan.unit_type else "EDIT  ",
             tid, mod.name, plan.resolved_type or plan.unit_type or "(modeldb only)")
    log.info("  backups -> %s", backup_root)

    def backup_and(rel: str) -> Path:
        target = mod.data / rel
        if target.exists():
            bpath = backup_root / "data" / rel
            bpath.parent.mkdir(parents=True, exist_ok=True)
            if not bpath.exists():
                shutil.copy2(target, bpath)
            manifest["backed_up"].append(rel)
            file_op("BACKUP", target, f"-> {bpath}")
        else:
            manifest["created"].append(rel)
        return target

    def write_text(rel: str, text: str, encoding: str) -> None:
        # 92a: a mod on M2EX's text models gets descr_model_battle.txt instead
        rel, text, encoding = modeltext.redirect(mod, rel, text, encoding, [r for _src, r in plan.copies])
        target = backup_and(rel)
        target.parent.mkdir(parents=True, exist_ok=True)
        # descr_mount.txt is held with its own line endings, the rest with \n
        target.write_text(text, encoding=encoding,
                          newline="" if rel == "descr_mount.txt" else None)
        file_op("WRITE", target, f"{encoding}, {len(text)} chars")

    def copy_file(src: Path, rel: str) -> None:
        target = backup_and(rel)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, target)
        stamp_written(target)
        file_op("COPY", target, f"from {src}")

    if plan.edu_text:
        write_text("export_descr_unit.txt", plan.edu_text, edu_mod.ENCODING)
    if plan.eop_texts or plan.eop_removes:
        eop.write_split(mod, plan.eop_texts, plan.eop_removes, backup_root, manifest)
    if plan.loc_text:
        write_text("text/export_units.txt", plan.loc_text, plan.loc_encoding)
        enums = rome.enums_with(mod, plan.resolved_dict) if mod.game == "rome" else ""
        if enums:
            target = backup_and(rome.ENUMS)
            kb.write_text(target, enums, "latin-1")
            file_op("WRITE", target, "its keys listed beside its text")
    if plan.ref_texts:
        # buildings / campaigns / voice bank / Lua - some live outside data/, so
        # they go in the manifest by absolute path (same shape as the EOP files)
        unitrefs.write_refs(plan.ref_texts, backup_root, manifest, mod.data)
    if plan.modeldb_touched:
        write_text("unit_models/battle_models.modeldb", _modeldb_text(plan),
                   modeldb.ENCODING)
    if plan.mount_text:
        write_text("descr_mount.txt", plan.mount_text, mounts.ENCODING)
    for src, rel in plan.copies + plan.icon_copies:
        copy_file(src, rel)
    # one decode per source file however many faction folders it lands in
    _encoded: Dict[Path, bytes] = {}
    for src, rel in plan.icon_converts:
        data = _encoded.get(src)
        if data is None:
            data = _encoded[src] = _tga_bytes(src)
        target = backup_and(rel)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        file_op("CONVERT", target, f"TGA -> {target.suffix} from {src}")
    for rel in plan.deletes:
        target = mod.data / rel
        if target.exists():
            backup_and(rel)                    # back up, then remove: Undo restores it
            try:
                target.unlink()
                manifest.setdefault("deleted", []).append(rel)
                file_op("DELETE", target, "Undo puts it back")
            except OSError as exc:
                plan.warnings.append(_i18n.msg("eng.edit.could_not_delete_data", "could not delete data/{rel}: {exc}", rel=rel, exc=exc))
                log.warning("  could not delete %s: %s", target, exc)

    rec = {
        "id": tid,
        "when": time.strftime("%Y-%m-%d %H:%M:%S"),
        # no unit owns the plan -> it came from bmdb mode (plan_bmdb)
        "mode": "edit" if plan.unit_type else "bmdb",
        "action": "delete" if plan.request.delete else "edit",
        "source": mod.name,
        "source_root": str(mod.root),
        "dest": mod.name,
        "dest_root": str(mod.root),
        "unit_type": plan.unit_type,
        "resolved_type": plan.resolved_type,
        "options": {},
        "applied": True,
        "undone": False,
        "note": "",
        "summary": plan.summary(),
        "warnings": list(plan.warnings),
        "manifest": manifest,
        "backup_root": str(backup_root),
    }
    config.append_log(rec)
    counted(manifest)
    log.info("  done id=%s", tid)
    _invalidate(mod)
    return rec


def _invalidate(mod: Mod) -> None:
    """Every cached read of this mod is now stale - see :meth:`Mod.drop_caches`."""
    mod.drop_caches()


# ---------------------------------------------------------------------------
# detail payload for the editor UI


def unit_detail(mod: Mod, unit_type: str) -> dict:
    """Everything the unit editor needs for one unit."""
    unit = mod.edu.by_type().get(unit_type)
    if unit is None:
        raise KeyError(_i18n.msg("eng.edit.unit_not_found_in_2", "unit {unit_type} not found in {name}", unit_type=repr(unit_type), name=mod.name))
    loc = mod.loc.get(unit.dictionary)
    users = _model_users(mod, skip_unit=unit_type)
    entries = mod.modeldb.by_name()

    models = []
    slots_for: Dict[str, List[str]] = {}
    pools = edu_mod.soldier_slots(unit.raw)      # a mixed unit names its models in a block
    for s in pools:
        slots_for.setdefault(s["model"].lower(), []).append(s["slot"])
    if unit.soldier_model and not pools:
        slots_for.setdefault(unit.soldier_model.lower(), []).append("soldier")
    for i, o in enumerate(unit.officers, 1):
        slots_for.setdefault(o.lower(), []).append(f"officer#{i}")
    for i, a in enumerate(unit.armour_ug_models, 1):
        slots_for.setdefault(a.lower(), []).append(f"armour_ug_models#{i}")
    mount_model = mod.mount_model(unit.mount) if unit.mount else None
    if mount_model:
        slots_for.setdefault(mount_model.lower(), []).append(f"mount ({unit.mount})")

    for name in list(dict.fromkeys(list(unit.model_names())
                                   + ([mount_model] if mount_model else []))):
        e = entries.get(name.lower())
        if e is None:
            models.append({"name": name, "missing": True,
                           "slots": slots_for.get(name.lower(), [])})
            continue
        models.append(model_payload(e, slots_for.get(e.name, []),
                                    sorted(set(users.get(e.name, []))), mod=mod))

    all_factions = all_mod_factions(mod)
    return {
        "mod": mod.name,
        "type": unit.type,
        "dictionary": unit.dictionary,
        # M2TWEOP: which file this unit's block is in, so the editor can say where
        # a save lands - an EOP unit's edit never touches export_descr_unit.txt.
        "eop": unit.is_eop,
        "eop_file": eop.rel_to_root(mod, unit.eop_file) if unit.is_eop else "",
        "fields": edu_mod.block_fields(unit.raw),
        # M2EX: the models of a `soldiers` block, each with its armour level
        "soldier_slots": pools,
        # the toolkit's own note, kept apart from `fields` because it is not one:
        # no game file has it and the engine never reads it
        "tier": unit.tier,
        "tier_variant": unit.variant,
        "loc": {"name": (loc.name if loc else "") or "",
                "descr": (loc.descr if loc else "") or "",
                "descr_short": (loc.descr_short if loc else "") or ""},
        "models": models,
        "model_names": sorted(entries.keys()),
        # every skeleton the mod's entries already name: the animation boxes'
        # suggestions
        "skeleton_names": sorted(mod.modeldb.all_skeletons()),
        "icons": [{"rel": rel, "kind": kind}
                  for _abs, rel, kind in _unit_icon_files(mod, unit.dictionary)],
        # the same files grouped by content: one row per DISTINCT picture, with
        # every faction folder that holds it
        "icon_variants": icon_variants(mod, unit.dictionary),
        "icon_coverage": icon_coverage(mod, unit),
        "known_fields": edu_mod.known_fields(bool(getattr(mod, "m2ex", False)), mod.game == "rome"),
        "soldier_pools": {"skeleton": next((s["model"] for s in pools if s["level"] is None), ""),
                          "tiers": [{"level": level, "models": list(models)}
                                    for level, models in unit.soldier_tiers]} if pools else None,
        "unit_count": len(mod.edu.units),
        # 39: what this unit is past, and the file's own ceiling unless M2EX
        # lifts it. Shown, never enforced.
        "ceilings": educeil.unit_findings(unit.raw, unit.type, educeil.limits(mod)),
        "roster_ceilings": modflags.uncapped(educeil.mod_findings(mod.edu.units), mod),
        # the faction checklists (EDU ownership/eras, and a model's skins) offer
        # every faction the mod knows about, not just the ones this unit has
        "all_factions": all_factions,
        "faction_names": {f: mod.faction_names.get(f.lower(), "") for f in all_factions},
        "unknown_factions": unknown_mod_factions(mod),
        "unit_types": sorted(u.type for u in mod.edu.units),
    }


def model_payload(e: "modeldb.ModelEntry", slots=(), used_by=(), mod=None) -> dict:
    """One modeldb entry as the editor's model card reads it.

    Shared by the unit editor (the entries one unit points at) and bmdb mode
    (any entry in the mod), so both render and edit an entry identically.
    With ``mod``, ``absent`` lists the paths no file answers (98e).
    """
    slot_paths = modeldb.path_slots(e)
    used = list(used_by)
    folder = folder_info(e)
    from_game: List[str] = []
    return {
        "absent": absent_files(mod, slot_paths, from_game) if mod is not None else [],
        "from_game": from_game,
        # 98e: the strays with a file of the same name in <home>/textures too,
        # the trap a player fell in: they edited that one, the game read this
        "twins": ([p for p in folder["stray_textures"]
                   if (mod.data / folder["home"] / TEXTURE_SUBDIR / _basename(p)).is_file()]
                  if mod is not None else []),
        "name": e.name,
        "missing": False,
        "slots": list(slots),
        "scale": e.scale,
        "lods": [{"mesh": m, "distance": d} for m, d in e.lods],
        "paths": slot_paths,
        "factions": [t.faction for t in e.main_textures],   # file order, not sorted
        "attach_factions": [t.faction for t in e.attach_textures],
        "has_attach": bool(e.attach_textures),
        "textures": _texture_table(slot_paths),
        "texture_defaults": _texture_defaults(slot_paths),
        "folder": folder,
        "skeletons": sorted(set(s for s in e.skeletons() if s)),
        # the animation records themselves, in file order, for the editor's
        # mount type / skeleton boxes
        "animations": [{"mount_type": a.mount_type, "primary": a.primary_skeleton,
                        "secondary": a.secondary_skeleton} for a in e.animations],
        # the whole list, not a sample: it backs the "shared with" dropdown
        "used_by": used,
        "shared": bool(used),
    }


def absent_files(mod: Mod, slots, from_game: Optional[List[str]] = None) -> List[str]:
    """The mesh and texture paths of these slots that name no file anywhere.

    Not in the mod, and not in the base game it leans on either (98f): a path
    only the game has is collected into ``from_game`` when a list is given,
    since the game draws it and the editor says where it comes from instead.
    Sprites are left out: a sprite path is a pack name the game reads two files
    from, and checking it is the sprite tab's business. The editor marks the
    absent boxes as naming nothing, which is a different thing from a box edited.
    """
    from . import gamepack
    out: List[str] = []
    for value in _real(s["value"] for s in slots
                       if s["kind"] in ("mesh", "texture", "normal")):
        if (mod.data / value).is_file():
            continue
        where = gamepack.exists(value, mod)
        if where:
            if from_game is not None and where in gamepack.BASE:
                from_game.append(value)
            continue
        out.append(value)
    return out


#: Tokens a modeldb texture record may carry that are NOT faction slots. `merc`
#: is the mercenary skin, verified against every mercenary unit in DaC and TATR.
MODELDB_SPECIAL = ("merc",)


def mod_faction_slots(mod: Mod) -> List[str]:
    """The faction slots this mod really has, from ``descr_sm_factions.txt``.

    Empty when the mod has no roster - then every caller falls back to what the
    files use, which is the old behaviour.
    """
    from . import factions as fac_mod
    try:
        return [f.lower() for f in fac_mod.faction_slots(mod)]
    except Exception:                       # unreadable roster is not fatal here
        return []


def all_mod_factions(mod: Mod) -> List[str]:
    """Every faction slot the skin checklists may offer.

    The roster is the truth: `data/ui/units/<folder>` is NOT - a mod inherits
    hundreds of vanilla folders it has no faction for, which is where names like
    `anduin` and both `merc` and `mercs` came from. Ownership lines are not the
    truth either, since one may name a CULTURE rather than a faction.

    A token the modeldb already uses is still listed, because unticking it would
    silently drop a skin somebody wrote. :func:`unknown_mod_factions` is what
    tells them apart on screen.
    """
    slots = mod_faction_slots(mod)
    used = {t.faction.lower() for e in mod.model_view.entries for t in e.main_textures}
    if not slots:                           # no roster - fall back to what is used
        return sorted(used | {f.lower() for u in mod.edu.units for f in u.ownership})
    return sorted(set(slots) | used | set(MODELDB_SPECIAL))


def unknown_mod_factions(mod: Mod) -> List[str]:
    """Tokens the checklists offer that the faction roster does not define."""
    slots = mod_faction_slots(mod)
    if not slots:
        return []
    known = set(slots) | set(MODELDB_SPECIAL)
    return sorted(f for f in all_mod_factions(mod) if f not in known)


def _texture_table(slots: List[dict]) -> Dict[str, Dict[str, str]]:
    """``faction -> {texture, normal, sprite, attach_texture, attach_normal}``."""
    out: Dict[str, Dict[str, str]] = {}
    for s in slots:
        key = TEXTURE_KINDS.get((s["group"], s["kind"]))
        if key:
            out.setdefault(s["faction"], {})[key] = s["value"]
    return out


def _texture_defaults(slots: List[dict]) -> Dict[str, str]:
    """The value each texture kind most factions already share.

    That is what "default textures - used by every faction unless it has its own"
    is seeded with, so opening an entry and saving it changes nothing.
    """
    buckets: Dict[str, List[str]] = {}
    for s in slots:
        key = TEXTURE_KINDS.get((s["group"], s["kind"]))
        if key and s["value"]:
            buckets.setdefault(key, []).append(s["value"])
    return {k: max(set(v), key=v.count) for k, v in buckets.items()}
