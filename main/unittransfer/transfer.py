"""Cross-mod unit transfer (Stage 4): interactive, in-place, undoable.

Pipeline:
  plan_transfer(source, unit_type, dest, options) -> TransferPlan
      resolves the dependency set, decides bmdb dedup/rename per model, detects the
      unit-name conflict, and collects warnings (excluded secondaries, missing
      skeletons, missing files).
  apply_transfer(plan) -> record dict
      writes changes DIRECTLY into the destination mod, backing up every touched
      file first, and appends a log record containing the undo manifest.
  undo(transfer_id) -> restores backups / deletes created files.

Options let the user include or exclude officer / crew / mount models; excluded
secondaries keep their original EDU name and raise a warning (they must already
exist in the destination). bmdb rule: same name + identical content -> reuse;
same name + different content -> the incoming entry is renamed and every EDU
model reference is updated to match.
"""
from __future__ import annotations

import filecmp
import logging
import os
import re
import shutil
from dataclasses import dataclass, field, asdict, replace as dc_replace
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from . import banners as banners_mod
from . import (config, edu as edu_mod, effects as effects_mod,
               engines as engines_mod, eop, localization,
               modeldb, mounts, projectiles as projectiles_mod, sounds)
from . import animloose, animpack
from . import keyblock as kb
from .logutil import block, caught, counted, file_op, fingerprint, log
from . import rome, weaponsounds
from .mod import Mod, ModDataError
from . import i18n as _i18n


# Human-readable names of the EDU field groups a base / replaced unit can supply,
# keyed by the group key used in `base_field_groups`.
_MODEL_GROUP_NAMES = {
    "soldier": "soldier line",
    "officer": "officers",
    "mount": "mount",
    "armour_ug_models": "armour upgrade models",
    "ship": "crew",
}


# --------------------------------------------------------------------------
@dataclass
class TransferOptions:
    include_officers: bool = True
    include_mount: bool = True
    include_crew: bool = True          # ship / engine / mounted_engine / animal group
    include_projectile: bool = True    # copy the projectile def(s) into descr_projectile.txt
    # copy the siege-engine definition: the descr_engines.txt block(s), their
    # descr_engine_skeleton.txt entries, every mesh/bonemap/collision/reference-
    # points file they name, the textures baked into those meshes, and the engine
    # animations under animations/engine/.
    include_engine: bool = True
    # individual secondary MODEL names (officer/mount/crew) to force-exclude even
    # when their group is included - lets the user pick models one by one instead of
    # all-or-none. Lowercased model names. Excluded models keep their EDU name and
    # must already exist in the destination (same rule as an unticked group).
    exclude_models: List[str] = field(default_factory=list)
    # Where the transferred unit's EDU block is written in the destination:
    #   "auto"  mirror the source unit - an M2TWEOP unit stays an M2TWEOP unit
    #           when the destination has an EOP folder, otherwise it lands in the
    #           EDU (the destination is not running the extender, so a file in a
    #           folder nothing reads would just make the unit vanish)
    #   "eop"   force its own M2TWEOP unit file, which keeps it off the 500-unit
    #           vanilla cap - the reason to want this for a normal unit
    #   "edu"   force data/export_descr_unit.txt
    # See :mod:`unittransfer.eop`.
    eop_target: str = "auto"
    # 92d: a banner the unit carries that the destination has not got:
    #   "port"  bring the source's banner into descr_banners_new.xml (default)
    #   "swap"  use main_cavalry / main_infantry (the crusade banner for a holy
    #           one, none for a unit-specific one)
    banner_mode: str = "port"
    # 92c: copy only the skins the unit's owners in the destination wear. Off by
    # default: a DaC unit with a dozen faction skins brings a dozen sets of
    # .texture files for a faction that wears one
    own_skins_only: bool = False
    # Which destination faction each source faction is written under, in the
    # EDU's ownership/era lines, the modeldb's skin records and the card
    # folders: {source code: destination code}, "" leaving it out. A faction
    # not named takes the plan's proposal (see `_plan_faction_map`).
    faction_map: Dict[str, str] = field(default_factory=dict)
    # The skin a mount wears for an owner its battle model has none for:
    # {source faction: "<source entry>|<faction whose skin>"}. An owner not
    # named takes the plan's proposal (see `_mount_owner_skins`).
    mount_skins: Dict[str, str] = field(default_factory=dict)
    # Bring the projectiles' effect sets on a destination NOT marked M2EX too,
    # the user having been told the plain engine's effect table may drop them.
    # An M2EX destination brings them whatever this says.
    import_effects: bool = False
    # 92b: "Let the faction recruit them" - recruit pools for the unit, through
    # the Recruitment tab's own writer (buildings.plan_edit), in the same job
    set_recruitment: bool = False
    # Add a Faction: a renamed copy takes the original's pools that name THIS
    # faction (the one the new faction was made on), written for its own owners
    recruit_as: str = ""
    # What the transfer produces in the destination:
    #   "new"     the unit arrives as its OWN entry - a new unit type, a new
    #             dictionary entry, its own icons (the default)
    #   "replace" the unit is written INTO an existing destination unit named by
    #             `replace_type`: no new EDU entry, no new dictionary, no new
    #             localisation. The destination unit keeps its type, name,
    #             description, stats, ownership and era, and only its MODELS are
    #             swapped for the transferred unit's - one field at a time can be
    #             switched over via `field_overrides` (the composer's B buttons),
    #             and the card / info card only come across when asked for.
    #   "models"  NOTHING is written but battle-model entries: the picked models'
    #             battle_models.modeldb records and the mesh/texture files they
    #             name land in the destination, and no EDU block, no dictionary,
    #             no localisation, no cards, no mount / projectile / engine
    #             definition and no voice entry are touched. What it is for is
    #             the case where the destination already has the unit and only
    #             wants its ART - or where the models are wanted in the mod
    #             before any unit is built on them. See `models_only`.
    #   "mount"   the same, narrowed to the unit's MOUNT: its descr_mount.txt
    #             block and the battle-model entry that block names (with its
    #             files and animations). Nothing else, no unit. For taking a
    #             mod's horses, camels or elephants without its riders.
    # The replaced unit must be the same `kind()` as the transferred one, exactly
    # as a base unit must: swapping a cavalry model into an infantry entry gives a
    # unit whose animations and stats don't match its models.
    mode: str = "new"
    replace_type: Optional[str] = None
    # "models" mode only: which of the unit's battle-model entries to import,
    # lowercased. Empty means every model the unit is affiliated with - the
    # soldier line, the mount's model, the officers and the armour-upgrade
    # models, exactly the set :func:`model_slots_for` names.
    models_only: List[str] = field(default_factory=list)
    # replace mode only: bring the source's unit card / info card across as the
    # replaced unit's (renamed to ITS dictionary, written into ITS faction
    # folders). Off by default - the replaced unit keeps the card it already has,
    # which is usually what "just give it better models" means.
    import_card: bool = False
    import_info_card: bool = False
    # unit-name conflict: "overwrite" | "rename" | "skip"
    on_conflict: str = "rename"
    new_type: Optional[str] = None     # required when on_conflict == "rename"
    new_dictionary: Optional[str] = None
    # What the PLAYER sees the unit called: the `name` half of the
    # text/export_units.txt record written for `new_dictionary`.
    #
    # A new dictionary key gets a brand-new localisation record, and until this
    # existed that record was always a straight copy of the source unit's - so
    # "New unit", which exists to make a unit of your own out of an existing one,
    # produced a unit with a new type, a new dictionary and the ORIGINAL's name
    # on screen, with no box anywhere that would change it. Renaming type and
    # dictionary is not renaming the unit; this is.
    #
    # None (the default) keeps the old behaviour of copying the source's name,
    # which is right for a cross-mod transfer: it really is the same unit.
    new_name: Optional[str] = None
    # "use another unit as base": a destination unit type whose stats/attrs are inherited
    base_type: Optional[str] = None
    # Which unit supplies each field group: "source" (default) or "base".
    # All need a base unit; each is offered only when the base actually has it.
    #   soldier_from -> the `soldier` line ONLY (model + count/mass/radius);
    #                   `armour_ug_models` always stays from the transferred unit
    #   officer_from -> every `officer` line
    #   mount_from   -> the `mount` line
    #   crew_from    -> `ship` / `engine` / `mounted_engine` / `animal`
    #   upgrade_from -> `armour_ug_models` (the armour-upgrade model list). Only
    #                   offered in replace mode; a base template leaves the
    #                   upgrade models with the transferred unit, as it always has.
    # A group taken from the base needs nothing copied - those models are already
    # in the destination.
    soldier_from: str = "source"
    officer_from: str = "source"
    mount_from: str = "source"
    crew_from: str = "source"
    upgrade_from: str = "source"
    # `mount_from == "base"` used to mean "ride the base unit's mount" - the
    # source's horse was left behind entirely. That is almost never what someone
    # picking a base wants: they pick one because the destination has the ANIMATIONS
    # for it, not because they wanted a different horse. So with this on (the
    # default) the source's mount comes across as its own descr_mount.txt block and
    # its own modeldb entry, and only its *animation set* is taken from the base's
    # mount - and only where the source's skeletons are missing from the
    # destination's modeldb, which is the case that would otherwise leave the mount
    # unanimated. Off = the old behaviour, the base's mount as-is.
    import_mount_with_base: bool = True
    # The officer version of the same three-way choice. Officers have their own
    # modeldb entries and so their own animation sets, so "port as is" (crash if
    # the destination lacks the skeleton), "port with the base's animations" and
    # "use the base's officers" are three different answers.
    import_officers_with_base: bool = True
    # Phase 83, the fourth answer: "bring its animations". Every skeleton a
    # copied model names (body and weapon) that the destination's pack lacks is
    # ported out of the source's packs with its animations - appended to the
    # destination's pack.dat and skeletons.dat, nothing unpacked - and renamed
    # in the copied entries when its name is taken there. On by default: it is
    # the one answer that keeps both the source's models and the source's
    # movement. Off = the three older answers only, and a missing one is left
    # missing, as before.
    bring_animations: bool = True
    # Phase 84: with the animations brought, also write what a pack rebuild
    # reads for them - each one as a loose .cas at its slot's path, its cues as
    # .evt files, and a type block per skeleton added to descr_skeleton.txt - so
    # a game that rebuilds its packs from that file keeps the unit. Its
    # Version line is not touched, so writing it never starts a rebuild.
    keep_rebuildable: bool = True
    # manual per-field EDU overrides: {field_key: full value string}
    field_overrides: Dict[str, str] = field(default_factory=dict)
    # what to do about copied mesh/texture files:
    #   "mod_folder"   copy everything into unit_models/<source mod name> (default)
    #   "reroute"      copy everything into ``asset_reroute_dir`` instead
    #   "use_existing" keep the destination's differing files
    #   "overwrite"    replace them with the source's
    # The two relocating modes rewrite the bmdb entry paths to match, so nothing
    # can collide - hence mod_folder is the default. Byte-identical files are
    # always reused in the non-relocating modes.
    asset_conflict: str = "mod_folder"
    # data-relative target folder for "reroute" (e.g. "unit_models/MyFolder")
    asset_reroute_dir: Optional[str] = None
    # Icons (ui/units, ui/unit_info) are looked up by faction folder + dictionary
    # name, so they CANNOT be relocated - only keep or replace.
    icon_conflict: str = "use_existing"
    # Siege-engine files (siege_engines/, animations/engine/) can't be relocated
    # either: descr_engines paths could be rewritten, but each mesh has its texture
    # paths baked into the binary. Overwriting a shared file (e.g. a stock
    # siege_engines/textures/mangonel.texture) would re-skin the DESTINATION's own
    # engines, so "use_existing" is the default - keep the destination's version
    # and report the difference.  "overwrite" | "use_existing"
    engine_conflict: str = "use_existing"
    # Mercenary attribute: adds the `mercenary_unit` attribute to the EDU block
    # and gives the copied bmdb entries a `merc` texture record.
    make_mercenary: bool = False
    # Mercenary icon folders: puts the unit card / info card in the mercs/merc
    # folders (pinned via card_pic_dir/info_pic_dir), independent of the flag above.
    merc_icons: bool = False
    # Voice: where the transferred unit's selection barks come from.
    #   "base" copy the BASE unit's voice entry (the default - a unit built on
    #          another one should sound like it, and its accent/voice_type already
    #          come from the base, so the entry lands in a block that exists)
    #   "unit" copy some OTHER destination unit's entry, named by `sound_donor`
    #          (base one unit for stats, another for the voice)
    #   "own"  bring the unit's OWN entry from the source mod, its name call
    #          and the sound files the destination lacks with it (96f)
    #   "none" write no voice entry at all
    # A copied voice also PINS the EDU's `accent` / `voice_type` to the donor's:
    # the entry is dead weight unless those two fields point at the same block.
    sound_mode: str = "base"
    sound_donor: Optional[str] = None


@dataclass
class AssetConflict:
    rel: str                 # path relative to data/ (same name + path in both mods)
    identical: bool          # True -> byte-for-byte equal (will be reused, no copy)
    src_size: int
    dst_size: int
    kind: str = "texture"    # "texture" | "mesh" | "icon" | "engine" | "effect"


@dataclass
class ModelAction:
    source_name: str
    action: str                        # "add" | "reuse_identical" | "rename"
    final_name: str                    # name used in destination
    reason: str = ""


@dataclass
class TransferPlan:
    unit_type: str
    dictionary: str
    source: Mod
    dest: Mod
    options: TransferOptions
    # unit conflict
    unit_conflict: bool = False
    # The destination type that already uses this unit's DICTIONARY, when that is
    # a different type. Two EDU entries sharing one dictionary share one
    # export_units record and one set of cards, so it counts as a conflict too.
    dict_conflict: str = ""
    resolved_type: str = ""            # type written into dest
    resolved_dict: str = ""            # dictionary written into dest
    # The name the PLAYER will see, written into the localisation record for
    # `resolved_dict`. "" means "keep the source unit's own name", which is what
    # a straight cross-mod transfer wants. See TransferOptions.new_name.
    resolved_name: str = ""
    skipped: bool = False
    # base templating
    base_unit: object = None                       # edu.Unit used as stat template (or None)
    # the entries or mount picked in Unit Transfer's galleries (PickedModels),
    # standing in for a unit; None for a real one, which apply looks up by type
    picked: object = None
    #: the unit as the destination's game can read it, when that is less than
    #: the source wrote (M2EX's lines, going to a mod that does not run on it)
    plain_unit: object = None
    base_error: str = ""                           # non-empty -> base invalid, block apply
    # "replace an existing unit": the destination unit whose block is rewritten in
    # place. "" in the normal (new unit) mode. When set, `base_unit` IS that unit -
    # replacing is a base template that also takes over the base's identity - and
    # `resolved_type` / `resolved_dict` are its own.
    replace_type: str = ""
    option_error: str = ""                         # non-empty -> options invalid, block apply
    icon_dir_overrides: Dict[str, str] = field(default_factory=dict)  # card/info_pic_dir fixes
    # EDU field groups taken wholesale from the base unit (officer / mount /
    # crew when their include box is off, and soldier when so chosen)
    base_field_groups: List[str] = field(default_factory=list)
    # models
    model_actions: List[ModelAction] = field(default_factory=list)
    model_renames: Dict[str, str] = field(default_factory=dict)   # old->new (for EDU rewrite)
    add_entries: List[Tuple[str, modeldb.ModelEntry]] = field(default_factory=list)  # (final_name, entry)
    # assets / icons
    asset_files: List[Tuple[Path, str]] = field(default_factory=list)   # (src_abs, rel_to_data)
    icon_files: List[Tuple[Path, str]] = field(default_factory=list)
    # files whose name+path already exist in the destination (byte-compared)
    asset_conflicts: List[AssetConflict] = field(default_factory=list)
    # mount definition (descr_mount.txt). Without this the EDU's `mount` field
    # points at nothing in the destination and the unit never appears in game.
    mount_action: str = ""           # "" | "add" | "reuse" | "rename" | "missing"
    mount_name: str = ""             # name written into the EDU
    mount_raw: str = ""              # block to append to the destination file
    mount_rename: Optional[Tuple[str, str]] = None   # (old, new)
    # "mount from base" + `import_mount_with_base`: the source's mount was brought
    # across anyway. `mount_anim_donor` is the base unit's mount modeldb entry
    # whose animation set the copied mount entry was given, and
    # `mount_skeletons_swapped` the source skeletons that were missing here and so
    # were replaced. Both empty when the source's own animations were kept.
    mount_from_base_import: bool = False
    mount_anim_donor: str = ""
    mount_skeletons_swapped: List[str] = field(default_factory=list)
    # The same three for the officers, which have their own modeldb entries and so
    # their own animation sets - see `officer_base_import`.
    officer_from_base_import: bool = False
    officer_anim_donor: str = ""
    officer_skeletons_swapped: List[str] = field(default_factory=list)
    # projectiles (descr_projectile.txt). rename map: old proj name -> resolved name
    # (only entries that were renamed on collision); raws to append; effect stats.
    projectile_renames: Dict[str, str] = field(default_factory=dict)
    projectile_raws: List[str] = field(default_factory=list)   # blocks to append
    projectile_actions: List[Tuple[str, str, str]] = field(default_factory=list)  # (name,action,detail)
    projectile_effects_blanked: int = 0    # effect lines rewritten to placeholder
    # 2026-12-14: the area effects (descr_area_effects.xml) the projectiles name,
    # (name, action, detail); the source's blocks to add; the base game's file
    # to start from when the destination has none of its own
    area_effect_actions: List[Tuple[str, str, str]] = field(default_factory=list)
    area_effect_chunks: List[str] = field(default_factory=list)
    area_effect_seed: str = ""
    # Effect-sets carried across instead of blanked, which only happens when the
    # DESTINATION is marked M2EX (see `_plan_effects`). Blocks are (file, raw)
    # pairs appended to the destination's file of that name; `effect_assets` are
    # their .CAS/texture paths, tracked apart from the rest so the conflict scan
    # can name them for what they are.
    effect_blocks: List[Tuple[str, str]] = field(default_factory=list)
    effect_actions: List[Tuple[str, str, str]] = field(default_factory=list)
    effect_assets: List[str] = field(default_factory=list)
    # An effect file the destination leaves to the base game is written from
    # the base game's own copy first (file -> that copy's path), so every set
    # the base declared there is kept; and a file its descr_effects.txt does
    # not load is added to it (seeded from the base's manifest the same way).
    effect_seeds: Dict[str, str] = field(default_factory=dict)
    effect_manifest_adds: List[str] = field(default_factory=list)
    # 92d: banners the unit carries and the destination has not got.
    # (kind, name, action, detail); action "port" | "swap" | "drop" | "blocked"
    banner_actions: List[Tuple[str, str, str, str]] = field(default_factory=list)
    banner_swaps: Dict[Tuple[str, str], str] = field(default_factory=dict)   # "" drops the line
    banner_text: str = ""            # the destination's descr_banners_new.xml, ported into
    # 92c: what "only the skins the new owners wear" left out
    skins_kept: List[str] = field(default_factory=list)
    skins_dropped: int = 0           # texture records taken out of the entries
    skins_saved_files: int = 0
    skins_saved_bytes: int = 0
    # 92b: (building line, level, requires) per pool the transfer adds, the
    # EDB as it would be written, and what is left recruitable nowhere
    recruit_pools: List[Tuple[str, str, str]] = field(default_factory=list)
    recruit_text: str = ""
    recruit_none: str = ""
    # 96f: source building lines that recruit the unit and that the destination
    # has not at all; the building import (Phase 76) brings them, pools included
    recruit_missing_lines: List[str] = field(default_factory=list)
    # siege engines (descr_engines.txt / descr_mounted_engines.txt /
    # descr_engine_skeleton.txt). See `_resolve_engines`.
    engine_actions: List[Tuple[str, str, str]] = field(default_factory=list)  # (name,action,detail)
    engine_renames: Dict[str, str] = field(default_factory=dict)   # EDU field key -> new engine name
    engine_raws: List[str] = field(default_factory=list)           # -> descr_engines.txt
    mounted_engine_raws: List[str] = field(default_factory=list)   # -> descr_mounted_engines.txt
    engine_skeleton_raws: List[str] = field(default_factory=list)  # -> descr_engine_skeleton.txt
    engine_skeleton_actions: List[Tuple[str, str, str]] = field(default_factory=list)
    engine_skeleton_renames: Dict[str, str] = field(default_factory=dict)
    # data-relative paths in asset_files that belong to an engine (they follow
    # `engine_conflict`, not `asset_conflict`, and are never relocated)
    engine_assets: List[str] = field(default_factory=list)
    # files an engine references that the SOURCE mod does not contain -> they come
    # from the vanilla game and are not ours to copy
    engine_vanilla_refs: List[str] = field(default_factory=list)
    # ...of those, the ones the DESTINATION *does* contain: the destination's own
    # override will be used instead of vanilla, which may not match the engine
    engine_dest_overrides: List[str] = field(default_factory=list)
    # projectiles an engine's `attack_stat` lines fire (merged into the unit's)
    engine_projectiles: List[str] = field(default_factory=list)
    # relocation (reroute / mod_folder): old data-rel path -> new data-rel path.
    # Applied to the copied files AND to the added bmdb entries' path strings.
    path_map: Dict[str, str] = field(default_factory=dict)
    reroute_dir: str = ""            # data-relative folder the assets were moved to
    # a sprite whose path the destination already uses for a different sprite:
    # old .spr path -> its new name (see `_rename_colliding_sprites`). Applied to
    # the added bmdb entries with path_map; the sheets are moved in asset_files.
    sprite_renames: Dict[str, str] = field(default_factory=dict)
    # factions the copied bmdb entries must carry a texture for (set when a base
    # unit or an override changes ownership); empty means "leave textures alone"
    texture_factions: List[str] = field(default_factory=list)
    texture_donor: str = ""          # faction whose skin the new records clone
    # source faction -> destination faction it is written under ("" = left
    # out), one row each for the faction prompt, and the reverse for the cards
    faction_map: Dict[str, str] = field(default_factory=dict)
    faction_rows: List[Dict] = field(default_factory=list)
    faction_source: Dict[str, str] = field(default_factory=dict)
    # one row per owner the mount's battle model has no skin for
    mount_skin_rows: List[Dict] = field(default_factory=list)
    mercenary: bool = False         # unit is being turned into a mercenary
    merc_icons: bool = False         # card/info card pinned to the mercs/merc folders
    # voice bank (export_descr_sounds_units_voice.txt). See `_resolve_sound`.
    sound_action: str = ""           # "" | "copy" | "none" | "missing" | "no_base"
    sound_donor: str = ""            # destination unit whose entry is copied
    sound_accent: str = ""           # accent/class the copy lands in - also forced
    sound_class: str = ""            # onto the EDU block's accent / voice_type
    sound_text: str = ""             # whole new voice-bank file ("" = unchanged)
    sound_detail: str = ""           # human-readable note for the summary
    # 96f, sound_mode "own": (path under data/, bytes) of each sound brought, and
    # the compiled events files that go so the game rebuilds them
    sound_files: List[Tuple[str, bytes]] = field(default_factory=list)
    sound_compiled: List[str] = field(default_factory=list)
    # 132d: (a unit of the destination, ":pri" / ":sec" / "") per `unit` line of
    # descr_sounds_weapons.txt the new unit joins, so its gun or engine is heard
    weapon_sounds: List[Tuple[str, str]] = field(default_factory=list)
    # 1 if this transfer adds a NEW unit type to the destination EDU, else 0
    # (overwrite/skip add none) - drives the 500 vanilla unit-limit warning. A
    # unit written as an M2TWEOP unit adds none either: the cap is a property of
    # export_descr_unit.txt, and staying out of it is the whole point of EOP.
    dest_new_units: int = 1
    # M2TWEOP: absolute path of the unit file this transfer writes ("" = the unit
    # goes into data/export_descr_unit.txt like any other).
    eop_file: str = ""
    # An existing EOP unit this transfer overwrites, so its old file is rewritten
    # (or removed) instead of the EDU. "" when no such conflict.
    eop_replaced: str = ""
    # diagnostics
    excluded_secondaries: List[str] = field(default_factory=list)
    missing_models: List[str] = field(default_factory=list)
    missing_skeletons: List[str] = field(default_factory=list)
    # A missing skeleton is only actionable if you know WHICH copied model asks for
    # it: the soldier line's is fixed by taking the soldier from the base/replaced
    # unit, an officer's or a mount's is not. `skeleton_models` maps each missing
    # skeleton to the source model names that reference it; `soldier_model_name` is
    # the soldier-line model this transfer actually copies ("" when the soldier
    # comes from the base, so no soldier skeleton can be missing).
    skeleton_models: Dict[str, List[str]] = field(default_factory=dict)
    #: weapon skeletons (a modeldb record's primary/secondary weapon lists) the
    #: destination has not got, and the models naming them. Reported apart: one
    #: only matters when the mesh has vertices weighted to the weapon bones, and
    #: most entries carry weapon skeletons they never use (Phase 79)
    missing_weapon_skeletons: List[str] = field(default_factory=list)
    weapon_skeleton_models: Dict[str, List[str]] = field(default_factory=dict)
    #: Phase 83: the pack port that brings the missing skeletons, when
    #: ``bring_animations`` is on and there were any; ``anim_port_error`` says
    #: why none could be planned (the destination plays vanilla's packs...)
    anim_port: Optional[animpack.PortPlan] = None
    anim_port_error: str = ""
    #: the weapon skeletons among those brought, reported apart
    anim_port_weapons: List[str] = field(default_factory=list)
    #: Phase 84: the loose files and descr_skeleton.txt blocks that keep the
    #: brought skeletons rebuildable, when ``keep_rebuildable`` is on
    anim_loose: Optional["animloose.Rebuild"] = None
    #: factions the unit's ``ownership`` and ``era`` lines named that the
    #: destination has not got, left out of the block, by line
    #: (``{"ownership": ["united"]}``). The engine refuses the whole EDU on
    #: one ("Invalid ownership type 'united'"), found in game on 2026-09-26
    factions_dropped: Dict[str, List[str]] = field(default_factory=dict)
    #: an engine block's ``shot_pfx_*`` lines naming an effect set the
    #: destination does not declare, commented out: (engine, key, set)
    engine_effects_dropped: List[Tuple[str, str, str]] = field(default_factory=list)
    #: the soldier count held to the engine's 100, as (was, now), when the
    #: destination's own units never go past it. Found in game on 2026-09-26:
    #: "Invalid number of soldiers 120" for DaC's Moria Balrog in Reforged
    soldiers_held: Tuple[int, int] = (0, 0)
    #: every other Phase 39 ceiling the composed block is past, reported only
    ceilings: List[str] = field(default_factory=list)
    #: what the skeletons were held against: "pack" (the destination's own
    #: skeletons.idx) or "modeldb" (a mod with no pack of its own)
    skeletons_from: str = "modeldb"
    soldier_model_name: str = ""
    #: copied model name (lowercased) -> the slot it fills for THIS unit, one of
    #: :data:`SLOT_ORDER`. What the fix for a missing animation is depends
    #: entirely on which slot asked for it, and that is not recoverable from the
    #: modeldb entry alone.
    model_slots: Dict[str, str] = field(default_factory=dict)
    #: the base / replaced unit's soldier model, when the soldier line comes from
    #: it - used to say the unit will now animate like that unit instead
    base_soldier_model: str = ""
    #: the two skeleton sets differ, so the unit moves differently after this
    soldier_anim_changed: Tuple[str, str] = ("", "")
    missing_assets: List[str] = field(default_factory=list)
    # 98f: files the source mod names and does not ship, found in its base game.
    # Copied out of the game when the destination does not reach the same game;
    # listed here, and not copied, when it does
    base_game_assets: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    # Fatal planner findings that do not fit the more specific base/option fields.
    # Keep these separate so callers can render every blocking problem together.
    errors: List[str] = field(default_factory=list)
    #: Rome 6: ``{a model of the destination's own: factions to give its first skin to}``, a
    #: horse or an elephant a ported unit rides (romeport.dress)
    give_skins: Dict[str, List[str]] = field(default_factory=dict)
    # Rome 3: what was chosen for a Rome unit and what stays behind (romeport.Port)
    rome: Optional[dict] = None

    @property
    def models_mode(self) -> bool:
        """This plan imports battle-model entries and nothing else.

        See :attr:`TransferOptions.mode`. Everything that makes a transfer a
        *unit* - the EDU block, the localisation, the cards, the mount /
        projectile / engine definitions, the voice entry - is skipped, so every
        field describing those stays at its default.
        """
        return (self.options.mode or "new").lower() in ("models", "mount")

    @property
    def mount_only(self) -> bool:
        """The ``mount`` mode: a models-only run whose one entry is the unit's
        mount, which also brings that mount's descr_mount.txt block."""
        return (self.options.mode or "new").lower() == "mount"

    def _missing_for(self, slot: str) -> List[str]:
        """Missing skeletons whose most important asker fills ``slot``."""
        out = []
        for s in self.missing_skeletons:
            roles = {self.model_slots.get(o.lower(), "armour")
                     for o in self.skeleton_models.get(s, [])}
            best = next((r for r in SLOT_ORDER if r in roles), "armour")
            if best == slot:
                out.append(s)
        return out

    def soldier_skeletons_missing(self) -> List[str]:
        """The missing skeletons the soldier-line model is the one asking for.

        These are the ones the Soldier row can fix: hand that group to the base /
        replaced unit and the entry is not copied at all, so nothing asks the
        destination for an animation set it does not have.
        """
        if not self.soldier_model_name:
            return []
        return self._missing_for("soldier")

    def mount_skeletons_missing(self) -> List[str]:
        return self._missing_for("mount")

    def officer_skeletons_missing(self) -> List[str]:
        return self._missing_for("officer")

    def cosmetic_skeletons_missing(self) -> List[str]:
        """Missing skeletons only an armour-upgrade entry asks for.

        Not a crash. The engine takes the unit's animation from the SOLDIER
        entry; an armour-upgrade entry is a visual swap at that armour level, so
        its own skeleton line is never the one played.
        """
        return self._missing_for("armour")

    def _skel_where(self) -> str:
        return (f"{self.dest.name}'s "
                + ("skeleton pack" if self.skeletons_from == "pack" else "modeldb"))

    def _faction_lines(self) -> List[str]:
        if not self.factions_dropped:
            return []
        gone = sorted({f for fs in self.factions_dropped.values() for f in fs})
        where = ", ".join(self.factions_dropped)
        L = [f"  ! FACTIONS - {', '.join(gone)} {'is' if len(gone) == 1 else 'are'} not a faction in "
             f"{self.dest.name}, so {'it is' if len(gone) == 1 else 'they are'} left out of the unit's "
             f"{where} (the game refuses the whole unit file on one it does not know)"]
        if "ownership" in self.factions_dropped and self.factions_left_only_slave:
            L.append("  ! OWNERSHIP - no faction of the destination owns this unit now; it is "
                     "left to the rebels (slave). Set its ownership before playing it.")
        return L

    #: set by :func:`_drop_unknown_factions` when nothing but ``slave`` is left
    factions_left_only_slave: bool = False

    def _anim_port_lines(self) -> List[str]:
        """Phase 83: what bringing the animations will do, one line a skeleton."""
        if self.anim_port_error:
            return [f"  ! ANIMATIONS NOT BROUGHT - {self.anim_port_error}"]
        port = self.anim_port
        if port is None or not port.skeletons:
            return []
        t = port.totals()
        mb = (t["anim bytes appended"] + t["skeleton bytes appended"]) / 1e6
        L = [f"  + ANIMATIONS BROUGHT from {self.source.name}'s packs: "
             f"{len(port.skeletons)} skeleton(s), {t['animations append'] + t['animations append_renamed']} "
             f"animation(s) appended ({mb:.2f} MB), {t['animations reuse'] + t['animations reuse_content']} "
             f"already in {self.dest.name} byte for byte"]
        say = {"add": "added", "rename": "added as {n}", "reuse": "already there",
               "reuse_as": "already there as {n}"}
        weap = {w.lower() for w in self.anim_port_weapons}
        for sk in port.skeletons:
            c = sk.counts
            L.append(f"      - {sk.name}{' (weapon)' if sk.name.lower() in weap else ''}: "
                     + say[sk.action].format(n=sk.dest_name)
                     + f"; its {sk.slots} slots filled by {c.get('append', 0) + c.get('append_renamed', 0)} "
                       f"appended, {c.get('reuse', 0) + c.get('reuse_content', 0)} reused, "
                       f"{c.get('shared', 0)} shared")
        lo = self.anim_loose
        if lo is not None and (lo.files or lo.blocks):
            d = lo.payload()
            L.append(f"  + KEPT REBUILDABLE: {d['cas']} loose .cas and {d['evt']} .evt file(s) "
                     f"({d['bytes'] / 1e6:.2f} MB) and {len(lo.blocks)} type block(s) added to "
                     f"descr_skeleton.txt, so a pack rebuild keeps them"
                     + (f"; {lo.present} file(s) already there" if lo.present else ""))
            L.extend(f"      - {n}" for n in lo.notes)
        return L

    def _weapon_lines(self) -> List[str]:
        if not self.missing_weapon_skeletons:
            return []
        who = ", ".join(sorted({m for s in self.missing_weapon_skeletons
                                for m in self.weapon_skeleton_models.get(s, [])}))
        return ["  - WEAPON ANIMATION - " + ", ".join(self.missing_weapon_skeletons)
                + f" absent from {self._skel_where()}, named as weapon skeletons by "
                f"'{who}'. This only shows if the mesh has vertices weighted to the "
                "weapon bones (a bowstring, a flag, a javelin); most entries carry "
                "weapon skeletons they never use, because modeldb entries are copied "
                "whole. Import the animation set if that weapon should move."]

    def _models_summary(self) -> List[str]:
        """The `models` mode's own summary body.

        The ordinary one is a report about a UNIT, and read against a plan that
        writes no unit every second line of it says "nothing" - so this says the
        one thing that happened instead: which entries land, where their files
        go, and what the destination already had.
        """
        adds = [a for a in self.model_actions if a.action == "add"]
        reuse = [a for a in self.model_actions if a.action == "reuse_identical"]
        ren = [a for a in self.model_actions if a.action == "rename"]
        L = (["  MOUNT ONLY: no unit is written - only the mount's descr_mount.txt "
              "block and its battle-model entry"] + self._mount_lines()
             if self.mount_only else
             ["  BMDB ENTRIES ONLY: no unit is written - no EDU block, no dictionary "
              "entry, no localisation, no cards, no mount / projectile / engine "
              "definition, no voice entry"])
        L.append(f"  models: {len(adds)} add, {len(reuse)} reuse-identical, {len(ren)} renamed")
        for a in adds:
            L.append(f"      add bmdb '{a.final_name}'"
                     + (f" ({self.model_slots[a.source_name]})"
                        if a.source_name in self.model_slots else ""))
        for a in ren:
            L.append(f"      renamed bmdb '{a.source_name}' -> '{a.final_name}' ({a.reason})")
        for a in reuse:
            L.append(f"      reuse existing bmdb '{a.final_name}' ({a.reason})")
        L.append(f"  asset files: {len(self.asset_files)}")
        if self.reroute_dir:
            L.append(f"  RELOCATED assets -> {self.reroute_dir}/  "
                     f"({len(self.path_map)} file(s), bmdb paths rewritten)")
        for old, new in self.sprite_renames.items():
            L.append(f"  SPRITE RENAMED {old} -> {new} (the destination has another there)")
        if self.asset_conflicts:
            ident = [c for c in self.asset_conflicts if c.identical]
            diff = [c for c in self.asset_conflicts if not c.identical]
            L.append(f"  asset name/path conflicts: {len(self.asset_conflicts)} "
                     f"({len(ident)} byte-identical -> reuse, {len(diff)} differ)")
            for c in diff:
                mode = ("OVERWRITE destination" if self.options.asset_conflict == "overwrite"
                        else "keep existing (use destination's)")
                L.append(f"      - [{c.kind}] {c.rel}  (src {c.src_size}B vs "
                         f"dest {c.dst_size}B) -> {mode}")
        if self.missing_models:
            L.append("  ! model entries NOT found in source modeldb: "
                     + ", ".join(self.missing_models))
        # An entry whose animation set the destination hasn't got crashes the game
        # the moment something DRAWS it. Nothing here draws it - no unit points at
        # these entries yet - so it is a warning about the unit you are about to
        # build on them, not about this import.
        L.extend(self._anim_port_lines())
        if self.missing_skeletons:
            L.append("  ! ANIMATION - " + ", ".join(self.missing_skeletons)
                     + f" absent from {self._skel_where()}, asked for by "
                     + ", ".join(sorted({m for ms in self.skeleton_models.values()
                                         for m in ms}))
                     + ". Nothing draws these entries yet, so nothing crashes today - "
                       "but a unit pointed at one will, on load. Import the animation "
                       "set (anim pack / descr_skeleton) before you use it.")
        L.extend(self._weapon_lines())
        if self.base_game_assets:
            L.append(f"  {len(self.base_game_assets)} referenced files come from the base game, "
                     "which the destination reads too (not copied)")
        if self.missing_assets:
            L.append(f"  ! {len(self.missing_assets)} referenced files not found on disk (skipped)")
        for w in self.warnings:
            L.append("  - " + w)
        return L

    def _mount_lines(self) -> List[str]:
        if self.mount_action == "add":
            return [f"  mount '{self.mount_name}' -> ADDED to descr_mount.txt"]
        if self.mount_action == "rename":
            return [f"  mount exists with different stats -> RENAMED to "
                    f"'{self.mount_name}' in descr_mount.txt"]
        if self.mount_action == "reuse":
            return [f"  mount '{self.mount_name}' already in destination descr_mount.txt (reused)"]
        if self.mount_action == "missing":
            return ["  ! mount NOT found in source descr_mount.txt"]
        return []

    def summary(self) -> str:
        L = [f"{'Import the mount of' if self.mount_only else 'Import battle models of' if self.models_mode else 'Transfer'} "
             f"'{self.unit_type}'  {self.source.name} -> {self.dest.name}"]
        if self.errors:
            L.extend("  ! ERROR: " + error for error in self.errors)
            return "\n".join(L)
        if self.base_error:
            L.append("  ! BASE ERROR: " + self.base_error)
            return "\n".join(L)
        if self.option_error:
            L.append("  ! OPTION ERROR: " + self.option_error)
            return "\n".join(L)
        if self.models_mode:
            return "\n".join(L + self._models_summary())
        if self.replace_type:
            L.append(f"  REPLACING '{self.replace_type}' in {self.dest.name}: its EDU block is "
                     "rewritten in place - no new unit type, no new dictionary entry")
            # only the model groups the transferred unit actually has are a choice
            src_unit = self.source.edu.by_type().get(self.unit_type)
            has = {"soldier": bool(getattr(src_unit, "soldier_model", "")),
                   "officer": bool(getattr(src_unit, "officers", None)),
                   "armour_ug_models": bool(getattr(src_unit, "armour_ug_models", None)),
                   "mount": bool(getattr(src_unit, "mount", ""))}
            groups = [g for g in ("soldier", "officer", "armour_ug_models", "mount")
                      if has.get(g)]
            taken = [g for g in groups if g not in self.base_field_groups]
            kept = [g for g in groups if g in self.base_field_groups]
            L.append("      models taken from '" + self.unit_type + "': "
                     + (", ".join(_MODEL_GROUP_NAMES[g] for g in taken) or "none")
                     + (f" (kept from '{self.replace_type}': "
                        + ", ".join(_MODEL_GROUP_NAMES[g] for g in kept) + ")" if kept else ""))
            L.append(f"      stats/attributes/ownership/era stay '{self.replace_type}'s"
                     + (f", overridden field(s): {', '.join(sorted(self.options.field_overrides))}"
                        if self.options.field_overrides else ""))
            L.append("      unit card: " + ("IMPORTED from the source"
                                            if self.options.import_card else "kept"))
            L.append("      info card: " + ("IMPORTED from the source"
                                            if self.options.import_info_card else "kept"))
            L.append(f"      localisation untouched - '{self.replace_type}' keeps its name "
                     "and description")
        elif self.base_unit is not None:
            L.append(f"  base template: '{self.options.base_type}' (stats/attrs/ownership/era inherited)")
        if self.mercenary:
            L.append(f"  MERCENARY ATTRIBUTE: +{MERC_ATTR} attribute, +'{MERC_TEX_FACTION}' bmdb skin")
        if self.merc_icons:
            L.append(f"  MERCENARY ICONS: -> {MERC_CARD_DIR}/ + {MERC_INFO_DIR}/")
        if self.sound_action == "copy":
            L.append(f"  voice: copied {self.sound_donor}'s Unit_Select entry into "
                     f"{self.sound_accent}/{self.sound_class} "
                     f"(EDU accent + voice_type pinned to match)")
            if self.sound_files:
                L.append(f"  voice: {len(self.sound_files)} sound file(s) brought loose, "
                         f"{len(self.sound_compiled)} compiled events file(s) removed")
        elif self.sound_action in ("missing", "no_base"):
            L.append("  ! voice: " + self.sound_detail)
        elif self.sound_action == "none" and self.sound_detail:
            L.append("  voice: " + self.sound_detail)
        for like, qualifier in self.weapon_sounds:
            L.append(f"  weapon sound: added beside '{like}{qualifier}' in {weaponsounds.REL}; "
                     "the game builds its compiled sounds again on its next start")
        if self.options.field_overrides:
            L.append("  field overrides: " + ", ".join(sorted(self.options.field_overrides)))
        if self.skipped:
            L.append("  SKIPPED (unit already exists and conflict=skip)")
            return "\n".join(L)
        if self.unit_conflict:
            mode = self.options.on_conflict
            if mode == "rename":
                why = ("dictionary used by '" + self.dict_conflict + "'"
                       if self.dict_conflict and self.resolved_type == self.unit_type
                       else "unit exists")
                L.append(f"  {why} -> RENAMED to '{self.resolved_type}' (dict '{self.resolved_dict}')")
                if self.resolved_name:
                    L.append(f"      displayed name: '{self.resolved_name}'")
            elif mode == "overwrite":
                L.append("  unit exists -> OVERWRITE")
        if self.eop_file:
            L.append(f"  M2TWEOP UNIT: written to {eop.rel_to_root(self.dest, self.eop_file)} "
                     "(outside export_descr_unit.txt, so outside the 500-unit cap)")
        adds = [a for a in self.model_actions if a.action == "add"]
        reuse = [a for a in self.model_actions if a.action == "reuse_identical"]
        ren = [a for a in self.model_actions if a.action == "rename"]
        L.append(f"  models: {len(adds)} add, {len(reuse)} reuse-identical, {len(ren)} renamed")
        for a in ren:
            L.append(f"      renamed bmdb '{a.source_name}' -> '{a.final_name}' ({a.reason})")
        for a in reuse:
            L.append(f"      reuse existing bmdb '{a.final_name}' (identical incl. filenames)")
        if self.mount_action == "rename":
            L.append(f"  mount exists with different stats -> RENAMED to "
                     f"'{self.mount_name}' in descr_mount.txt (EDU updated)")
        else:
            L.extend(self._mount_lines())
        if self.mount_from_base_import:
            L.append("  mount taken from the transferred unit even though the base "
                     "supplies the mount group (its model and definition come across)")
        if self.mount_anim_donor:
            L.append(f"      its animations come from '{self.mount_anim_donor}' (the base "
                     f"unit's mount) - {', '.join(self.mount_skeletons_swapped)} "
                     f"{'is' if len(self.mount_skeletons_swapped) == 1 else 'are'} "
                     "not in the destination's modeldb")
        for name, action, detail in self.projectile_actions:
            verb = {"add": "ADDED to", "rename": "RENAMED in", "reuse": "reused in",
                    "missing": "MISSING from"}.get(action, action)
            L.append(f"  projectile '{name}' -> {verb} {self.dest.descr_projectile_path.name} ({detail})")
        for name, action, detail in self.area_effect_actions:
            verb = {"add": "ADDED to", "reuse": "reused in", "keep": "KEPT as it is in",
                    "missing": "MISSING from"}.get(action, action)
            L.append(f"  area effect '{name}' -> {verb} descr_area_effects.xml ({detail})")
        if self.projectile_effects_blanked:
            L.append(f"      {self.projectile_effects_blanked} effect line(s) -> "
                     "'invisible_placeholder_set' (effects not ported - re-add by hand)")
        for name, action, detail in self.effect_actions:
            verb = {"add": "ADDED to", "reuse": "already in",
                    "missing": "NOT in the source's",
                    "blocked": "left as the placeholder:"}.get(action, action)
            L.append(f"      effect set '{name}' -> {verb} {detail}")
        if self.effect_assets:
            L.append(f"      effect files copied: {len(self.effect_assets)} "
                     f"({', '.join(self.effect_assets[:4])}"
                     f"{', …' if len(self.effect_assets) > 4 else ''})")
        for name, action, detail in self.engine_actions:
            # `detail` opens with the file the action applies to - descr_engines.txt
            # for a ground engine, descr_mounted_engines.txt for a mounted one
            verb = {"add": "ADDED to", "rename": "RENAMED in", "reuse": "reused in",
                    "missing": "MISSING from"}.get(action, action)
            L.append(f"  siege engine '{name}' -> {verb} {detail}")
        for name, action, detail in self.engine_skeleton_actions:
            verb = {"add": "ADDED to", "rename": "RENAMED in", "reuse": "reused in",
                    "vanilla": "left to VANILLA in"}.get(action, action)
            L.append(f"      engine skeleton '{name}' -> {verb} "
                     f"descr_engine_skeleton.txt ({detail})")
        if self.engine_assets:
            L.append(f"      engine files copied: {len(self.engine_assets)} "
                     "(meshes, bone maps, collision, reference points, baked textures, "
                     "engine animations)")
        if self.engine_vanilla_refs:
            L.append(f"      {len(self.engine_vanilla_refs)} referenced file(s) are "
                     "VANILLA (not overridden by the source) - not copied:")
            for r in self.engine_vanilla_refs:
                L.append(f"          - {r}")
        if self.engine_dest_overrides:
            L.append("      ! DESTINATION OVERRIDES a vanilla file the engine needs "
                     "(its version wins - verify it matches):")
            for r in self.engine_dest_overrides:
                L.append(f"          - {r}")
        L.append(f"  asset files: {len(self.asset_files)}   icon files: {len(self.icon_files)}")
        if self.reroute_dir:
            L.append(f"  RELOCATED assets -> {self.reroute_dir}/  "
                     f"({len(self.path_map)} file(s), bmdb paths rewritten)")
        for old, new in self.sprite_renames.items():
            L.append(f"  SPRITE RENAMED {old} -> {new} (the destination has another there)")
        if self.asset_conflicts:
            ident = [c for c in self.asset_conflicts if c.identical]
            diff = [c for c in self.asset_conflicts if not c.identical]
            L.append(f"  asset name/path conflicts: {len(self.asset_conflicts)} "
                     f"({len(ident)} byte-identical -> reuse, {len(diff)} differ)")
            for c in diff:
                mode_key = (self.options.icon_conflict if c.kind == "icon"
                            else self.options.engine_conflict if c.kind == "engine"
                            else self.options.asset_conflict)
                mode = ("OVERWRITE destination" if mode_key == "overwrite"
                        else "keep existing (use destination's)")
                L.append(f"      - [{c.kind}] {c.rel}  (src {c.src_size}B vs "
                         f"dest {c.dst_size}B) -> {mode}")
        if self.excluded_secondaries:
            L.append("  ! EXCLUDED secondary models (kept name, must exist in destination):")
            for s in self.excluded_secondaries:
                L.append(f"      - {s}")
        if self.missing_models:
            L.append("  ! model entries NOT found in source modeldb: " + ", ".join(self.missing_models))
        L.extend(self._anim_port_lines())
        L.extend(self._faction_lines())
        if self.soldiers_held[0]:
            L.append(f"  ! SOLDIERS - {self.soldiers_held[0]} men is over the engine's "
                     f"{self.soldiers_held[1]}, and none of {self.dest.name}'s own units goes "
                     f"past it, so it is written as {self.soldiers_held[1]} (the game refuses "
                     f"the whole unit file otherwise; {self.source.name} lifts the limit "
                     "and this mod does not)")
        for c in self.ceilings:
            L.append(f"  ! CEILING - {c}")
        # The soldier line's missing animations get their own ONE-LINE entry, tagged
        # "(soldier line)": the composer shows that case beside the Soldier row (the
        # row that fixes it) and drops this line to avoid saying it twice. Keeping it
        # here regardless is deliberate - the diagnostic log must still record it.
        soldier = self.soldier_skeletons_missing()
        if soldier:
            L.append("  ! ANIMATION WARNING (soldier line) - "
                     + ", ".join(soldier)
                     + f" absent from {self._skel_where()}, asked for by the "
                     f"soldier model '{self.soldier_model_name}'. The game CRASHES on "
                     "load. Set Soldier to the base / replaced unit, or import the "
                     "animation set yourself first (anim pack / descr_skeleton) - only "
                     "do that if you already know how.")
        for slot, label, fix in (
                ("mount", "mount", "Pick “port with the base's animations” for the "
                                   "mount, or import the animation set yourself."),
                ("officer", "officer", "Pick “port with the base's animations” for the "
                                       "officers, or import the animation set yourself.")):
            miss = self._missing_for(slot)
            if miss:
                who = ", ".join(sorted({m for s in miss
                                        for m in self.skeleton_models.get(s, [])}))
                L.append(f"  ! ANIMATION WARNING ({label}) - " + ", ".join(miss)
                         + f" absent from {self._skel_where()}, asked for by "
                         f"'{who}'. The game CRASHES on load. " + fix)
        cosmetic = self.cosmetic_skeletons_missing()
        if cosmetic:
            L.append("  - armour-upgrade models name animation(s) this mod has not got ("
                     + ", ".join(cosmetic) + "). Not a crash: the engine animates the "
                     "unit from its SOLDIER entry and an upgrade level is a visual swap.")
        L.extend(self._weapon_lines())
        if self.base_game_assets:
            L.append(f"  {len(self.base_game_assets)} referenced files come from the base game, "
                     "which the destination reads too (not copied)")
        if self.missing_assets:
            L.append(f"  ! {len(self.missing_assets)} referenced files not found on disk (skipped)")
        for w in self.warnings:
            L.append("  - " + w)
        return "\n".join(L)


# --------------------------------------------------------------------------
#: Model slots, most animation-significant first. A missing skeleton is blamed on
#: the highest slot that asks for it, because that is the one whose fix is real:
#:
#:   soldier - the entry the engine takes the unit's animation from. Missing = crash.
#:   mount / officer - their own entries, each with its own animation set. Missing =
#:     crash, fixable by borrowing the base unit's equivalent entry's animations.
#:   armour - an armour-upgrade level. A visual swap only; the soldier entry still
#:     drives the animation, so a missing skeleton here is cosmetic.
SLOT_ORDER = ("soldier", "mount", "officer", "armour")


def mount_kind(mod: Mod, unit) -> str:
    """What a unit rides: ``foot``, or its mount's ``class`` in descr_mount.txt
    (horse, camel, elephant...), or ``chariot`` for a mounted engine (96e5)."""
    if getattr(unit, "mounted_engine", None):
        return "chariot"
    if not getattr(unit, "mount", None):
        return "foot"
    try:
        m = mod.mount_def(unit.mount)
    except (OSError, AttributeError, ValueError):
        m = None
    return (m.mount_class if m and m.mount_class else unit.mount).strip().lower()


def model_slots_for(source: Mod, unit, base_groups=(), mount_name=None) -> Dict[str, str]:
    """``model name (lower) -> slot``, first slot in :data:`SLOT_ORDER` wins."""
    slots: Dict[str, str] = {}

    def put(name, slot: str) -> None:
        n = (name or "").strip().lower()
        if n:
            slots.setdefault(n, slot)

    base_groups = set(base_groups)
    if "soldier" not in base_groups:
        put(getattr(unit, "soldier_model", ""), "soldier")
    mount_name = getattr(unit, "mount", "") if mount_name is None else mount_name
    if "mount" not in base_groups and mount_name:
        for m in source.mount_models(mount_name):
            put(m, "mount")
    if "officer" not in base_groups:
        for o in unit.officers:
            put(o, "officer")
    if "armour_ug_models" not in base_groups:
        for m in unit.armour_ug_models:
            put(m, "armour")
    put(getattr(unit, "dismount_model", ""), "armour")
    if "soldier" not in base_groups:      # a mixed unit's pools go with its soldier model
        for _level, pool in getattr(unit, "soldier_tiers", ()):
            for m in pool:
                put(m, "armour")
    for m in getattr(unit, "picked", ()):
        put(m, "entry")
    return slots


@dataclass
class PickedModels:
    """No unit: the battle-model entries, or the one mount, picked in Unit
    Transfer's Model entries / Mounts galleries. It stands where a unit would in
    a `models` or `mount` plan, which reads nothing of a unit but these fields:
    the entries to copy (`picked`), the mount whose block comes too, and an
    empty soldier line, officer list, upgrade list and ownership."""
    type: str
    picked: List[str]
    mount: str = ""
    dictionary: str = ""
    soldier_model: str = ""
    soldier_tiers: List[tuple] = field(default_factory=list)
    officers: List[str] = field(default_factory=list)
    armour_ug_models: List[str] = field(default_factory=list)
    dismount_model: str = ""
    ownership: List[str] = field(default_factory=list)

    def model_names(self) -> List[str]:
        return list(self.picked)

    def kind(self) -> str:
        return ""


def plan_picked(source: Mod, dest: Mod, entries=(), mount: str = "",
                options: Optional[TransferOptions] = None) -> TransferPlan:
    """Plan the import of picked entries, or of one picked mount, with no unit.

    ``mount`` set: that descr_mount.txt block and the entry it names, as the
    `mount` mode brings a unit's. Otherwise ``entries``: those modeldb entries
    and their files, as the `models` mode does. Several mounts are several
    plans, since a plan holds one mount block.
    """
    opts = dc_replace(options or TransferOptions(), base_type=None, replace_type=None,
                      field_overrides={})
    if mount:
        picked = PickedModels(type=f"mount {mount}", picked=source.mount_models(mount), mount=mount)
        opts = dc_replace(opts, mode="mount", models_only=[])
    else:
        names = list(dict.fromkeys(str(e).strip().lower() for e in entries if str(e).strip()))
        picked = PickedModels(type=", ".join(names[:3]) + (f" +{len(names) - 3}" if len(names) > 3 else ""),
                              picked=names)
        opts = dc_replace(opts, mode="models", models_only=names)
    return plan_transfer(source, picked.type, dest, opts, unit=picked)


def unit_model_index(source: Mod, unit_type: str) -> List[Dict]:
    """Every battle-model entry a unit is affiliated with, and where its files sit.

    What the composer lists in `models` mode. One row per entry, in the order
    :func:`model_slots_for` names them - soldier line, mount, officers, armour
    upgrades - carrying the slot it fills for THIS unit, the data-relative
    folder(s) its meshes and textures live in, and the counts behind them.

    The folders are the point of the list as much as the names are: importing an
    entry is importing the files it names, and "which folder does this thing
    actually live in" is the question you cannot answer from the entry name.
    """
    unit = source.edu.by_type().get(unit_type)
    if unit is None:
        raise KeyError(_i18n.msg("eng.transfer.unit_not_found_in", "unit {unit_type} not found in {name}", unit_type=repr(unit_type), name=source.name))
    out: List[Dict] = []
    for name, slot in model_slots_for(source, unit).items():
        entry = source.modeldb.get(name)
        if entry is None:
            # the EDU names an entry this mod's modeldb has not got - it cannot be
            # imported, and saying so is more use than leaving it off the list
            out.append({"name": name, "slot": slot, "found": False,
                        "folders": [], "meshes": 0, "textures": 0, "missing": 0,
                        "skeletons": [], "factions": []})
            continue
        meshes = entry.mesh_files()
        textures = entry.texture_files()
        folders, seen = [], set()
        for rel in meshes + textures:
            d = rel.rsplit("/", 1)[0] if "/" in rel else ""
            k = d.lower()
            if d and k not in seen:
                seen.add(k)
                folders.append(d)
        missing = sum(1 for rel in meshes + textures
                      if not (source.data / rel).exists())
        out.append({
            "name": name, "slot": slot, "found": True, "folders": folders,
            "meshes": len(meshes), "textures": len(textures), "missing": missing,
            "skeletons": sorted({s for s in entry.skeletons() if s}),
            "factions": entry.factions(),
        })
    return out


def _plain_for(plan: "TransferPlan", unit, dest: Mod):
    """``unit`` as ``dest``'s game can read it. The original game stops at the
    first line of M2EX's, so a mod not marked as M2EX gets none of them; one
    that is has what they name checked."""
    if not getattr(dest, "m2ex", False):
        raw, gone = edu_mod.without_m2ex(unit.raw)
        if not gone:
            return unit
        plan.warnings.append(_i18n.msg(
            "eng.transfer.m2ex_lines_left",
            "{dest} is not marked as running on M2EX, and the original game cannot read these lines, so they are "
            "left behind: {lines}. If it does run on M2EX, tick that on its Home card and plan again.",
            dest=dest.name, lines=", ".join(gone)))
        fresh = edu_mod.parse_text(raw).units[0]
        plan.plain_unit = dc_replace(fresh, is_eop=unit.is_eop, eop_file=unit.eop_file)
        return plan.plain_unit
    if unit.dismount_as and unit.dismount_as.lower() not in {u.type.lower() for u in dest.edu.units}:
        plan.warnings.append(_i18n.msg(
            "eng.transfer.dismount_as_missing",
            "on foot it fights as '{foot}', a unit {dest} does not have. Bring that one too, or change dismount_as.",
            foot=unit.dismount_as, dest=dest.name))
    skeletons = [s.strip() for s in dict(edu_mod.block_fields(unit.raw)).get("dismount_skeleton", "").split(",")]
    lost = [s for s in skeletons if s and s not in animpack.known_skeletons(dest.data, None)] \
        if any(skeletons) else []
    if lost:
        plan.warnings.append(_i18n.msg(
            "eng.transfer.dismount_skeleton_missing",
            "its dismount_skeleton names {names}, which {dest}'s animations do not have.",
            names=", ".join(lost), dest=dest.name))
    return unit


def _secondary_model_names(source: Mod, unit, opts: TransferOptions,
                           base_groups=(), mount_name=None):
    """Return (included_models, excluded_models).

    A group listed in ``base_groups`` comes from the base unit, so the source's
    models for it are neither copied nor "excluded" - nothing references them.
    Otherwise officers/mount/crew follow the include options. armour_ug_models
    stay from the transferred unit unless that group too was handed to the base
    (only replace mode offers that), so their models are normally always copied.
    """
    base_groups = set(base_groups)
    excl = {m.lower() for m in opts.exclude_models}   # individually-unticked models
    included: List[str] = []
    excluded: List[str] = []

    def route(name: str, group_on: bool):
        """Include a secondary model unless its group is off or it's individually
        unticked; excluded models keep their EDU name (must exist in the dest)."""
        n = name.lower()
        (included if (group_on and n not in excl) else excluded).append(n)

    if unit.soldier_model and "soldier" not in base_groups:
        included.append(unit.soldier_model.lower())
        included += [m.lower() for _level, pool in unit.soldier_tiers for m in pool]
    if "armour_ug_models" not in base_groups:
        for m in unit.armour_ug_models:
            included.append(m.lower())

    if unit.dismount_model:
        included.append(unit.dismount_model.lower())

    if "officer" not in base_groups:
        for off in unit.officers:
            route(off, opts.include_officers)

    mount_name = unit.mount if mount_name is None else mount_name
    if mount_name and "mount" not in base_groups:
        for mm in source.mount_models(mount_name):
            route(mm, opts.include_mount)

    # NOTE `ship` / `engine` / `mounted_engine` / `animal` are NOT battle-model
    # names - they name entries in descr_ship.txt / descr_engines.txt /
    # descr_mounted_engines.txt / descr_animals.txt. Feeding them to the modeldb
    # resolver only ever produced bogus "model not found" diagnostics. Engines are
    # resolved properly by `_resolve_engines`; ship/animal are warned about there.

    # de-dup preserving order
    def dedup(xs):
        seen, out = set(), []
        for x in xs:
            if x and x not in seen:
                seen.add(x); out.append(x)
        return out
    return dedup(included), dedup(excluded)


def mount_base_import(base_unit, dest: Mod, unit, opts: "TransferOptions"):
    """``(bring the source's mount across?, the base's mount entry to copy its
    animations from)`` for a transfer whose mount group comes from the base.

    Both are ``False``/``None`` unless every part of the case is present: the
    option is on, the mount really is set to come from the base, and BOTH units
    actually have a mount. A base with no mount still means "this unit loses its
    mount" - there would be nothing to inherit an animation set from, and quietly
    porting the mount instead would change what the toggle does.

    The entry can come back ``None`` while the import still goes ahead: that only
    means the base's mount names no modeldb entry we can read, so there is no
    animation set to borrow and the mount keeps its own (reported by the caller).
    """
    if not (opts.import_mount_with_base and opts.mount_from == "base"):
        return False, None
    base_mount = getattr(base_unit, "mount", "") if base_unit else ""
    if not base_mount or not getattr(unit, "mount", ""):
        return False, None
    model = dest.mount_model(base_mount)
    return True, (dest.modeldb.get(model) if model else None)


def officer_base_import(base_unit, dest: Mod, unit, opts: "TransferOptions"):
    """The officer version of :func:`mount_base_import`.

    An officer is a modeldb entry like any other and carries its own animation
    set, so the same two-step is available: bring the source's officers across
    but give them the base unit's officer's animations, which is the one set this
    mod is already known to have.
    """
    if not (opts.import_officers_with_base and opts.officer_from == "base"):
        return False, None
    base_officers = list(getattr(base_unit, "officers", []) or []) if base_unit else []
    if not base_officers or not unit.officers:
        return False, None
    return True, dest.modeldb.get(base_officers[0])


def _swap_entry_animations(plan: "TransferPlan", dest: Mod, model_name: str,
                           donor, what: str):
    """Give one copied modeldb entry ``donor``'s animation set.

    A skeleton is an ``animations/*.cas`` pack the destination either has or
    hasn't - copying the entry does not bring one along - so an entry whose
    skeletons are missing here is a model that does not animate, and the engine
    takes the whole game down on load rather than shrugging. The donor is by
    definition already working in this mod, so its records are the one animation
    set we know is safe. Everything else stays the copied entry's; only the
    skeleton names change.

    Returns ``(donor name, swapped skeletons)`` or ``("", [])``.
    """
    model_name = (model_name or "").lower()
    if not model_name:
        return "", []
    for i, (final_name, entry) in enumerate(plan.add_entries):
        if entry.name.lower() != model_name:
            continue
        known = animpack.known_skeletons(dest.data, dest.modeldb)
        missing = [s for s in dict.fromkeys(entry.skeletons()) if s and s not in known]
        if not missing:
            return "", []                # its own animations work here - keep them
        if donor is None or not donor.animations:
            plan.warnings.append(
                _i18n.msg("eng.transfer.model_needs_animation_s_which_does_mount", "mount model '{name}' needs animation(s) {missing}, which {name2} does not have, and the base unit's mount has no readable modeldb entry to borrow an animation set from. Copy the .cas files over by hand, or the game will crash on load.", name=entry.name, missing=', '.join(missing), name2=dest.name)
                if what == "mount" else
                _i18n.msg("eng.transfer.model_needs_animation_s_which_does_officer", "officer model '{name}' needs animation(s) {missing}, which {name2} does not have, and the base unit's officer has no readable modeldb entry to borrow an animation set from. Copy the .cas files over by hand, or the game will crash on load.", name=entry.name, missing=', '.join(missing), name2=dest.name))
            return "", []
        raw = modeldb.rewrite_animations(entry.raw, donor.animations,
                                         pad=entry.first_entry_pad)
        plan.add_entries[i] = (final_name, modeldb.ModelEntry(
            name=entry.name, scale=entry.scale, lods=entry.lods,
            main_textures=entry.main_textures, attach_textures=entry.attach_textures,
            animations=modeldb.merged_animations(entry.animations, donor.animations),
            torch_index=entry.torch_index, torch=entry.torch, raw=raw,
            first_entry_pad=entry.first_entry_pad))
        # This entry no longer asks for them - but another copied model might, and
        # dropping a skeleton this transfer still needs would hide a real problem.
        still_wanted = {s for n, e in plan.add_entries if n != final_name
                        for s in e.skeletons()}
        plan.missing_skeletons = [s for s in plan.missing_skeletons
                                  if s not in missing or s in still_wanted]
        plan.warnings.append(
            _i18n.msg("eng.transfer.the_s_model_uses_animation_s_mount", "the mount's model '{name}' uses animation(s) {missing}, which {name2} does not have. It was given '{name3}'s instead (the base unit's mount), so it animates like the base's - it may move unexpectedly in battle. Pick “port as is” for the mount to keep the original skeletons and copy them over yourself.", name=entry.name, missing=', '.join(missing), name2=dest.name, name3=donor.name)
            if what == "mount" else
            _i18n.msg("eng.transfer.the_s_model_uses_animation_s_officer", "the officer's model '{name}' uses animation(s) {missing}, which {name2} does not have. It was given '{name3}'s instead (the base unit's officer), so it animates like the base's - it may move unexpectedly in battle. Pick “port as is” for the officers to keep the original skeletons and copy them over yourself.", name=entry.name, missing=', '.join(missing), name2=dest.name, name3=donor.name))
        return donor.name, missing
    return "", []


def _plan_anim_port(plan: "TransferPlan", source: Mod, dest: Mod) -> None:
    """Phase 83: port every skeleton still missing (body and weapon) out of
    the source's packs, and point the copied entries at the names they land
    under. What the source cannot supply stays missing and is reported as
    before."""
    wanted = list(dict.fromkeys(plan.missing_skeletons + plan.missing_weapon_skeletons))
    if not wanted:
        return
    src, _whose = animpack.packs_for(source.data)
    if src is None or src.skels is None:
        plan.anim_port_error = (f"{source.name} has no skeleton pack, and vanilla's was not "
                                "found, so there is nothing to bring them from")
        return
    have = [s for s in wanted if src.skels.first(s) is not None]
    if not have:
        plan.anim_port_error = (f"{source.name}'s own skeleton pack has none of "
                                f"{', '.join(wanted)} either")
        return
    port = animpack.plan_port(source.data, dest.data, have, tag=_tag(source))
    if not port.ok:
        plan.anim_port_error = "; ".join(port.errors)
        return
    plan.anim_port = port
    plan.anim_port_weapons = [s for s in have if s in plan.missing_weapon_skeletons
                              and s not in plan.missing_skeletons]
    renames = port.renames
    if renames:
        for i, (final_name, entry) in enumerate(plan.add_entries):
            raw = modeldb.rename_skeletons(entry.raw, renames, pad=entry.first_entry_pad)
            if raw == entry.raw:
                continue
            plan.add_entries[i] = (final_name, modeldb.ModelEntry(
                name=entry.name, scale=entry.scale, lods=entry.lods,
                main_textures=entry.main_textures, attach_textures=entry.attach_textures,
                animations=modeldb.renamed_animations(entry.animations, renames),
                torch_index=entry.torch_index, torch=entry.torch, raw=raw,
                first_entry_pad=entry.first_entry_pad))
    brought = {s.lower() for s in have}
    plan.missing_skeletons = [s for s in plan.missing_skeletons if s.lower() not in brought]
    plan.missing_weapon_skeletons = [s for s in plan.missing_weapon_skeletons
                                     if s.lower() not in brought]
    for d in (plan.skeleton_models, plan.weapon_skeleton_models):
        for k in [k for k in d if k.lower() in brought]:
            del d[k]
    if port.notes:
        plan.warnings.extend(port.notes)
    if plan.options.keep_rebuildable:
        plan.anim_loose = animloose.for_port(port, source.data)
        plan.warnings.extend(plan.anim_loose.errors)
    else:
        plan.warnings.append(
            _i18n.msg("eng.transfer.the_animations_come_into_the_packs", "the animations come into the packs only: descr_skeleton.txt is left as it is and no loose .cas is written, so if the game ever rebuilds its packs from that file it cannot build these skeletons"))


def _apply_mount_anim_donor(plan: "TransferPlan", source: Mod, dest: Mod,
                            unit, donor) -> None:
    name, missing = _swap_entry_animations(
        plan, dest, source.mount_model(unit.mount), donor, "mount")
    plan.mount_anim_donor, plan.mount_skeletons_swapped = name, missing


def _apply_officer_anim_donor(plan: "TransferPlan", source: Mod, dest: Mod,
                              unit, donor) -> None:
    for off in unit.officers:
        name, missing = _swap_entry_animations(
            plan, dest, off, donor, "officer")
        if name:
            plan.officer_anim_donor = name
            plan.officer_skeletons_swapped += [s for s in missing
                                               if s not in plan.officer_skeletons_swapped]


def _area_doc(mod):
    """A mod's descr_area_effects.xml, parsed, and its text; (None, "") when
    it has none it can read."""
    from . import areaeffects
    path = Path(mod.data) / areaeffects.REL
    if not path.is_file():
        return None, ""
    text = kb.read_text(path, areaeffects.lx.ENCODING)
    try:
        return areaeffects.parse(text), text
    except Exception:  # noqa: BLE001 - an unreadable file is one we leave alone
        return None, text


def _area_items(doc) -> Dict[str, object]:
    from . import areaeffects
    return {(doc.field(n, "name") or "").lower(): n for n in areaeffects._items(doc)} if doc else {}


def _area_projectiles(source: Mod, names: List[str], seen: List[str]) -> List[str]:
    """2026-12-14: the projectiles the area effects ``names`` fire, following
    a set's members; every area effect reached is added to ``seen``."""
    from . import areaeffects
    doc, _t = _area_doc(source)
    items = _area_items(doc)
    out: List[str] = []
    todo = list(names)
    while todo:
        name = todo.pop(0)
        if not name or any(name.lower() == x.lower() for x in seen):
            continue
        seen.append(name)
        n = items.get(name.lower())
        if n is None:
            continue
        typ = doc.field(n, "type")
        if typ == "projectile" and doc.field(n, "projectile_type"):
            out.append(doc.field(n, "projectile_type"))
        elif typ == areaeffects.SET_TYPE:
            todo += [doc.value(e) for e in doc.kids(n, "effect")]
    return out


def _plan_area_effects(plan: "TransferPlan", source: Mod, dest: Mod, names: List[str]) -> None:
    """2026-12-14: each area effect the projectiles reach, added to the
    destination's descr_area_effects.xml, reused when it has one the same, or
    left as the destination's own (and said so) when it has one that differs."""
    if not names:
        return
    from . import areaeffects, gamepack
    sdoc, stext = _area_doc(source)
    sitems = _area_items(sdoc)
    ddoc, _dt = _area_doc(dest)
    if ddoc is None and not (Path(dest.data) / areaeffects.REL).is_file():
        # no file of its own: the game reads the base game's, so that is what
        # the additions go into
        path, _where = gamepack.lookup(areaeffects.REL, dest)
        if path is not None:
            plan.area_effect_seed = str(path)
            ddoc = areaeffects.parse(kb.read_text(Path(path), areaeffects.lx.ENCODING))
    ditems = _area_items(ddoc)
    squash = lambda t: re.sub(r"\s+", " ", t).strip().lower()  # noqa: E731
    for name in names:
        n = sitems.get(name.lower())
        if n is None:
            plan.area_effect_actions.append((name, "missing", "not declared in the source"))
            plan.warnings.append(_i18n.msg(
                "eng.transfer.area_effect_not_in_source",
                "area effect '{name}' is named by a projectile but {mod}'s descr_area_effects.xml does not declare it",
                name=name, mod=source.name))
            continue
        s0, s1 = areaeffects.lx.line_span(stext, n)
        chunk = stext[s0:s1]
        d = ditems.get(name.lower())
        if d is not None:
            dt = ddoc.text
            d0, d1 = areaeffects.lx.line_span(dt, d)
            if squash(dt[d0:d1]) == squash(chunk):
                plan.area_effect_actions.append((name, "reuse", "identical in destination"))
            else:
                plan.area_effect_actions.append((name, "keep", "the destination's own differs"))
                plan.warnings.append(_i18n.msg(
                    "eng.transfer.area_effect_differs",
                    "area effect '{name}' already exists in the destination and differs from the source's; the destination's is kept",
                    name=name))
            continue
        if ddoc is None:
            plan.area_effect_actions.append((name, "missing", "the destination has no descr_area_effects.xml"))
            plan.warnings.append(_i18n.msg(
                "eng.transfer.area_effect_no_file",
                "area effect '{name}' could not be added: the destination has no descr_area_effects.xml and the base game's could not be read",
                name=name))
            continue
        plan.area_effect_chunks.append(chunk)
        plan.area_effect_actions.append((name, "add", "new area effect"))


def _projectile_textures(source: Mod, rel: str) -> List[str]:
    """2026-12-14: the data-relative textures a projectile .cas names. A
    missile model writes them relative to its own folder
    (``textures\\ballista_bolt.tga`` beside ``models_missile/``); the game's
    ``.tga.dds`` comes along with each."""
    folder = rel.rsplit("/", 1)[0] if "/" in rel else ""
    try:
        blob = (source.data / rel).read_bytes()
    except OSError:
        return []
    # a .cas writes the name as a plain null-ended string, not length-led as a
    # .mesh does (engines.mesh_textures reads those)
    names = dict.fromkeys(m.decode("latin-1").replace("\\", "/").lstrip("/")
                          for m in re.findall(rb"[\x21-\x7e]{1,255}\.(?:tga|dds|texture)(?=\x00)", blob, re.I))
    out: List[str] = []
    for t in names:
        t = t[5:] if t.lower().startswith("data/") else t
        for cand in ([f"{folder}/{t}"] if folder else []) + [t]:
            if (source.data / cand).is_file() or (source.data / (cand + ".dds")).is_file():
                out += [c for c in (cand, cand + ".dds") if (source.data / c).is_file()]
                break
    return out


def _resolve_projectiles(plan: "TransferPlan", source: Mod, dest: Mod,
                         names: List[str], opts: "TransferOptions") -> None:
    """Plan the projectile blocks ``names`` needs in descr_projectile.txt.

    ``names`` are the projectiles a unit's stat lines and/or its siege engine's
    ``attack_stat`` lines fire; any ``flaming`` variant they reference is followed
    too. Each is reused when the destination already has an identical block, renamed
    on a name collision with different content, or added. Effect-set references the
    destination doesn't define are rewritten to the placeholder unless
    :func:`_plan_effects` brings them. EDU stat lines are repointed at apply time via
    ``plan.projectile_renames``.
    """
    wanted: List[str] = []
    for name in names:
        if name and not any(name.lower() == w.lower() for w in wanted):
            wanted.append(name)
    if not wanted:
        return
    # follow one level of `flaming <proj>` so a fiery variant doesn't dangle
    seed = list(wanted)
    for name in seed:
        sp = source.projectile_def(name)
        if sp and sp.flaming and sp.flaming not in wanted:
            wanted.append(sp.flaming)
    # 2026-12-14: and the area effects they name, to the projectiles those fire
    # (a ballista bolt bursting into grapeshot vanished when its area effect
    # was left behind), until nothing new turns up
    area_names: List[str] = []
    i = 0
    while i < len(wanted):
        sp = source.projectile_def(wanted[i])
        i += 1
        for extra in _area_projectiles(source, sp.area_effects if sp else [], area_names):
            if not any(extra.lower() == w.lower() for w in wanted):
                wanted.append(extra)
    _plan_area_effects(plan, source, dest, area_names)

    valid_effects = dest.effect_sets            # names the destination already defines
    dest_projs = dest.projectile_file
    taken = set(dest_projs.by_name().keys())
    resolved: Dict[str, str] = {}               # source name -> final dest name

    # First pass: decide the final name for every wanted projectile (needed so the
    # `flaming` cross-refs can be rewritten consistently).
    to_emit: List[projectiles_mod.Projectile] = []
    for name in wanted:
        sp = source.projectile_def(name)
        if sp is None:
            plan.projectile_actions.append((name, "missing",
                                            "not found in source descr_projectile.txt"))
            plan.warnings.append(
                _i18n.msg("eng.transfer.projectile_has_no_entry_in_the", "projectile '{name}' has no entry in the source descr_projectile.txt", name=name))
            continue
        dp = dest_projs.get(name)
        if dp is not None and dp.content_equals(sp):
            resolved[name.lower()] = dp.name
            plan.projectile_actions.append((name, "reuse", "identical in destination"))
        elif dp is not None:
            new_name = projectiles_mod.unique_projectile_name(name, taken, _tag(source))
            taken.add(new_name)
            resolved[name.lower()] = new_name
            plan.projectile_renames[name.lower()] = new_name
            plan.projectile_actions.append((name, "rename",
                                            f"name collision -> '{new_name}'"))
            to_emit.append(sp)
        else:
            taken.add(name)
            resolved[name.lower()] = name
            plan.projectile_actions.append((name, "add", "new projectile"))
            to_emit.append(sp)

    # flaming rename map: how to rewrite `flaming <x>` inside emitted blocks
    # (only projectiles that actually got a new name)
    flaming_map = {old: new for old, new in resolved.items()
                   if new and new.lower() != old}

    # Between the passes: work out which effect-sets can travel with the
    # projectiles instead of being blanked. Whatever comes back counts as valid
    # for the rewrite below, so those effect lines are left pointing at their real
    # names - which is the whole point, and why this runs BEFORE the emit loop.
    valid_effects = set(valid_effects) | _plan_effects(plan, source, dest, to_emit)

    # Second pass: build the raw blocks with names/flaming/effects rewritten, and
    # copy each projectile's .cas model files (outside unit_models/, so they're
    # never relocated - they keep their data/models_missile paths).
    valid_lower = {e.lower() for e in valid_effects}
    seen_pmodels = {rel for _, rel in plan.asset_files}
    untextured: List[str] = []
    for sp in to_emit:
        name_new = resolved.get(sp.name.lower())
        name_new = name_new if name_new and name_new != sp.name else None
        blanked = sum(1 for v in sp.effects.values()
                      if v and v.lower() not in valid_lower)
        plan.projectile_effects_blanked += blanked
        raw = projectiles_mod.rewrite_projectile_raw(
            sp.raw, name_new=name_new, flaming_map=flaming_map,
            valid_effects=valid_effects, mod_folder=Path(dest.root).name, rome=dest.game == "rome")
        plan.projectile_raws.append(raw)
        for rel in sp.models:
            if rel in seen_pmodels:
                continue
            seen_pmodels.add(rel)
            src_abs = source.data / rel
            if src_abs.exists():
                plan.asset_files.append((src_abs, rel))
                # 2026-12-14: and the textures the .cas names, beside it
                texs = _projectile_textures(source, rel)
                if not texs:
                    untextured.append(rel)
                for t in texs:
                    if t not in seen_pmodels:
                        seen_pmodels.add(t)
                        plan.asset_files.append((source.data / t, t))
            elif source.game == "rome" and _from_base_game(plan, source, dest, rel):
                pass
            else:
                plan.missing_assets.append(rel)

    added = [a for a in plan.projectile_actions if a[1] in ("add", "rename")]
    if added and plan.projectile_effects_blanked:
        if dest.m2ex:
            plan.warnings.append(_i18n.msg(
                "eng.transfer.projectile_import_special_effects_are_not_imported",
                "PROJECTILE IMPORT: special effects are NOT imported - the projectile's "
                "effect/impact lines were pointed at 'invisible_placeholder_set' where the "
                "destination lacks them. Re-add the real effects manually in the "
                "effect files descr_effects.txt lists."))
        else:
            plan.warnings.append(_i18n.msg(
                "eng.transfer.projectile_import_special_effects_are_not_imported_m2ex",
                "PROJECTILE IMPORT: special effects are NOT imported - the projectile's "
                "effect/impact lines were pointed at 'invisible_placeholder_set' where the "
                "destination lacks them. Re-add the real effects manually in the "
                "effect files descr_effects.txt lists."
                "  (Mark the destination as M2EX on its Home card and the sets the "
                "source defines are carried across instead.)"))
        # A name neither mod's readable files declare may still be the base
        # game's, in a file the destination leaves to it that is packed and so
        # cannot be read. Not proof it is missing, and not proof it is there:
        # blanked, as an unknown set always has been, but said apart.
        unread = dest.effect_index.files.unread
        src_sets = {e.lower() for e in source.effect_sets}
        unchecked = sorted({v for sp in to_emit for v in sp.effects.values()
                            if v and v.lower() not in valid_lower
                            and v.lower() not in src_sets}, key=str.lower)
        if unread and unchecked:
            plan.warnings.append(
                _i18n.msg("eng.transfer.unchecked_effects_effect_set_s_are", "UNCHECKED EFFECTS: {unchecked_n} effect set(s) ({unchecked}{x}) are in neither mod's own effect files. They may be the base game's, in one of the {unread_n} effect file(s) the destination leaves to it ({unread}{x2}), which are packed and cannot be read here, so they were blanked to be safe. If the unit showed them in the source mod, point those lines back at the real names by hand.", unchecked_n=len(unchecked), unchecked=', '.join(unchecked[:4]), x=', ...' if len(unchecked) > 4 else '', unread_n=len(unread), unread=', '.join(unread[:3]), x2=', ...' if len(unread) > 3 else ''))
    if untextured:
        plan.warnings.append(_i18n.msg(
            "eng.transfer.projectile_model_no_texture",
            "projectile model {models} names no texture that could be found in {mod}; check the missile renders and copy its texture if it is missing",
            models=", ".join(untextured[:4]) + (" ..." if len(untextured) > 4 else ""), mod=source.name))


def _plan_effects(plan: "TransferPlan", source: Mod, dest: Mod, to_emit) -> set:
    """Carry the projectiles' effect-sets across, for an M2EX destination only.

    A projectile names effect-SETS, and the sets live in effect files this transfer
    has never touched. Porting one has always meant pointing its effect lines at
    ``invisible_placeholder_set`` and telling the user to re-add the real thing by
    hand, because the alternative is writing into files shared by every projectile
    in the mod - and on a vanilla engine that is a real risk: how many effects it
    will load is one of the hardcoded tables, and a mod already near the end of it
    gets nothing for what sits past there. Silently.

    M2EX replaces those tables (see :mod:`unittransfer.modflags`), so a
    destination marked for it has the room, and the honest thing is to bring the
    effect across rather than a placeholder. That is the whole gate: the mark on
    the DESTINATION, because the destination is what gets written.

    "If found" is the other half. The effect files are mostly inherited from
    vanilla - the source mod does not contain those definitions either, it just
    references them - so a set the source does not declare is left to the
    placeholder exactly as before. Only what the source really has can travel.

    Returns the set names that came across, which the caller adds to the valid
    list so their effect lines keep pointing at the real name.
    """
    m2ex = getattr(dest, "m2ex", False)
    if not to_emit or not (m2ex or plan.options.import_effects):
        return set()
    wanted = [v for sp in to_emit for v in sp.effects.values() if v]
    if not wanted:
        return set()

    have_sets = {e.lower() for e in dest.effect_sets}
    have_effects = set(dest.effect_index.effects)
    src_idx = source.effect_index
    dest_files = dest.effect_index.files

    # A block goes into the destination's file of the same name, because which
    # file a set lives in is what it means to the engine. That file has to be
    # one the destination LOADS and SHIPS. One it leaves to the base game is
    # written from the base game's own copy first - a mod's copy replaces the
    # base's whole file, so starting from anything less would lose every set
    # the base declared there - and one its manifest does not load is added to
    # the manifest, seeded the same way. Only a file nothing here can read
    # (packed, and no pack had it) still stops the set, and says why.
    seeds: Dict[str, str] = {}
    manifest_adds: List[str] = []

    def why_not(rel: str) -> str:
        if not dest_files.loads(rel):
            if dest_files.source == "default":
                return (f"the destination's descr_effects.txt does not load {rel}, "
                        "and it has no manifest to add it to")
            if not dest_files.ships(effects_mod.MANIFEST):
                base_manifest = _base_effect_file(dest, effects_mod.MANIFEST)
                if base_manifest is None:
                    return f"the destination's descr_effects.txt does not load {rel}, and the base game's cannot be read"
                seeds[effects_mod.MANIFEST] = str(base_manifest)
            manifest_adds.append(rel)
        if not dest_files.ships(rel) and rel.lower() not in {m.lower() for m in manifest_adds}:
            base = dest_files.base_path(rel)
            if base is None:
                return (f"the destination leaves {rel} to the base game, which is packed "
                        "where it cannot be read, and writing it would replace the base game's whole file")
            seeds[rel] = str(base)
        return ""

    placeable: List[str] = []
    for name in dict.fromkeys(wanted):
        low = name.lower()
        bodies = [] if low in have_sets else src_idx.set_of(low)
        rels = {b.rel for b in bodies}
        for m in (m for b in bodies for m in b.members()):
            eb = src_idx.effect_of(m) if m.lower() not in have_effects else None
            if eb is not None:
                rels.add(eb.rel)
        kept = (dict(seeds), list(manifest_adds))
        why = next((w for w in (why_not(r) for r in sorted(rels)) if w), "")
        if why:
            # a set that cannot go leaves no seed or manifest line behind it
            seeds.clear(); seeds.update(kept[0])
            manifest_adds[:] = kept[1]
            plan.effect_actions.append((name, "blocked", why))
        else:
            placeable.append(name)
    blocks, missing = effects_mod.resolve(src_idx, placeable, have_sets, have_effects)

    for name in dict.fromkeys(w.lower() for w in placeable):
        if name in have_sets:
            plan.effect_actions.append((name, "reuse", "the destination's own files"))
    for name in missing:
        plan.effect_actions.append(
            (name, "missing", "effect files either - left as the placeholder"))

    imported = set()
    seen_assets = {rel for _, rel in plan.asset_files}
    landed = {b.rel.lower() for b in blocks}
    for rel, path in seeds.items():
        if rel.lower() in landed or (rel == effects_mod.MANIFEST and manifest_adds):
            plan.effect_seeds.setdefault(rel, path)
    for rel in dict.fromkeys(manifest_adds):
        if rel.lower() in landed and rel not in plan.effect_manifest_adds:
            plan.effect_manifest_adds.append(rel)
    for b in blocks:
        plan.effect_blocks.append((b.rel, b.raw))
        if b.kind == effects_mod.SET:
            imported.add(b.name.lower())
            plan.effect_actions.append((b.name, "add", b.rel))
        # The .CAS models and textures the effect draws with. Same rule the
        # projectile's own models follow: what the source has is copied, and what
        # it does not have is vanilla's and left alone rather than reported
        # missing - the source was relying on the engine's own copy too.
        for rel in b.assets():
            if rel in seen_assets:
                continue
            seen_assets.add(rel)
            src_abs = source.data / rel
            if src_abs.exists():
                plan.asset_files.append((src_abs, rel))
                plan.effect_assets.append(rel)

    if imported and m2ex:
        plan.warnings.append(
            _i18n.msg("eng.transfer.effects_imported_effect_set_s_the", "EFFECTS IMPORTED: {imported_n} effect set(s) the destination did not have were copied into its effect files, because it is marked as M2EX. On a vanilla engine this is what the 'effects are not imported' rule protects against: the engine's effect table has a fixed size and silently drops whatever is past the end of it. Untick M2EX to go back to placeholders.", imported_n=len(imported)))
    elif imported:
        plan.warnings.append(_i18n.msg(
            "eng.transfer.effects_imported_plain_engine",
            "EFFECTS ON THE PLAIN ENGINE: {imported_n} effect set(s) were copied into the effect files of a mod not marked as M2EX, as asked. The plain game's effect table has a fixed size and drops whatever is past its end without a word, so if a projectile shows nothing in battle, take some effects out or run the mod on M2EX.",
            imported_n=len(imported)))
    for rel in plan.effect_manifest_adds:
        plan.warnings.append(_i18n.msg(
            "eng.transfer.effects_manifest_add", "{rel} added to descr_effects.txt, so the game loads the effects brought into it",
            rel=rel))
    for rel in plan.effect_seeds:
        if rel != effects_mod.MANIFEST:
            plan.warnings.append(_i18n.msg(
                "eng.transfer.effects_seeded", "{rel} is now the mod's own, started from the base game's copy so every effect the base game declares there is kept",
                rel=rel))
    return imported


def _base_effect_file(mod: Mod, rel: str) -> Optional[Path]:
    """The base game's copy of one effect file: loose, else out of its packs."""
    base = effects_mod.base_data(mod.data)
    if base is not None and (base / rel).is_file():
        return base / rel
    return effects_mod.base_packed(mod.data, rel)


# --------------------------------------------------------------------------
# Siege engines
#
# A unit's EDU `engine` / `mounted_engine` field names a block in
# descr_engines.txt / descr_mounted_engines.txt - NOT a battle model. Carrying an
# artillery unit across needs that block, the files it names, the textures baked
# into its meshes, and each model group's descr_engine_skeleton.txt entry with the
# animation .CAS/.evt files under animations/engine/.
ENGINE_FIELDS = (("engine", "descr_engines.txt"),
                 ("mounted_engine", "descr_mounted_engines.txt"))


def _engine_asset(plan: "TransferPlan", source: Mod, dest: Mod, rel: str,
                  seen: set, why: str) -> None:
    """Queue one engine file for copying, or classify it as a vanilla reference.

    A file the SOURCE mod doesn't contain is a stock game file the mod never
    overrode - not ours to copy. If the DESTINATION *does* have that path, its own
    override wins over vanilla and may not be what the engine expects, so that case
    is flagged (this is the "keep an eye on overrides" case).
    """
    key = rel.lower()
    if key in seen or rel in seen:
        return
    seen.add(key)
    seen.add(rel)              # the model pass compares case-sensitively
    src_abs = source.data / rel
    if src_abs.exists():
        plan.asset_files.append((src_abs, rel))
        plan.engine_assets.append(rel)
        return
    from . import gamepack
    if gamepack.exists(rel, source) == gamepack.MODPACK:
        # the source's own file, kept in its packs (Crusades' mangonel
        # reference points): ours to copy, like a loose one
        path, _w = gamepack.lookup(rel, source)
        if path is not None:
            plan.asset_files.append((path, rel))
            plan.engine_assets.append(rel)
            return
    plan.engine_vanilla_refs.append(f"{rel}  ({why})")
    if (dest.data / rel).exists():
        plan.engine_dest_overrides.append(rel)


def _engine_mesh_textures(source: Mod, rel: str) -> Optional[List[str]]:
    """The textures baked into the engine mesh ``rel`` where it is the source's own,
    loose or in its packs; None for a mesh it leaves to the base game."""
    from . import gamepack
    path, where = gamepack.lookup(rel, source)
    if path is None or where not in (gamepack.MOD, gamepack.MODPACK):
        return None
    return engines_mod.mesh_textures(path)


def _resolve_engine_skeletons(plan: "TransferPlan", source: Mod, dest: Mod,
                              names: List[str], seen_assets: set,
                              allow_rename: bool = True) -> Dict[str, str]:
    """Plan the descr_engine_skeleton.txt entries an engine's model groups need.

    Returns the rename map (lowercased old name -> new) so the engine block's
    ``engine_skeleton`` lines can be repointed. Engine animations are stored loose
    under ``animations/engine/`` rather than in a unit anim pack, so the ``.CAS``
    and ``-evt:`` files are copied alongside.

    ``allow_rename=False`` for a MOUNTED engine: it names its skeleton through the
    block's ``class`` line, and those are the shared stock classes (serpentine /
    rocket_launcher / ballista) the destination almost always already defines. A
    rename there would fork an animation set for no gain, so an entry that already
    exists is kept as-is and merely flagged.
    """
    taken = set(dest.engine_skeleton_file.by_type().keys())
    renames: Dict[str, str] = {}
    for name in names:
        if name.lower() in plan.engine_skeleton_renames or any(
                a[0].lower() == name.lower() for a in plan.engine_skeleton_actions):
            continue
        src_s = source.engine_skeleton_def(name)
        if src_s is None:
            # not in the mod's file -> it inherits the vanilla definition. Fine when
            # the destination has it too (or it's a stock name); a problem when
            # neither mod defines it, which means the engine has no animation there.
            in_dest = dest.engine_skeleton_def(name) is not None
            plan.engine_skeleton_actions.append(
                (name, "vanilla",
                 "not in the source descr_engine_skeleton.txt (inherited from the "
                 "base game)" + ("" if in_dest else " - and ABSENT from the destination's")))
            if not in_dest:
                plan.warnings.append(
                    _i18n.msg("eng.transfer.engine_skeleton_is_defined_in_neither", "engine skeleton '{name}' is defined in NEITHER mod's descr_engine_skeleton.txt - it must exist in the base game or that model group will have no animation. Add the entry by hand if not.", name=name))
            continue
        dst_s = dest.engine_skeleton_def(name)
        if dst_s is not None and dst_s.content_equals(src_s):
            plan.engine_skeleton_actions.append((name, "reuse", "identical in destination"))
            continue
        if dst_s is not None and not allow_rename:
            plan.engine_skeleton_actions.append(
                (name, "reuse", "already in the destination descr_engine_skeleton.txt "
                                "with different animations - KEPT, not overwritten"))
            plan.warnings.append(
                _i18n.msg("eng.transfer.engine_skeleton_the_mounted_engines_class", "engine skeleton '{name}' (the mounted engine's `class`) already exists in the destination descr_engine_skeleton.txt with different animations. The destination's entry is kept - the mounted engine will use it, which normally works fine. Compare the two by hand if the firing animation looks wrong.", name=name))
            continue
        if dst_s is not None:
            new_name = engines_mod.unique_engine_name(name, taken, _tag(source))
            taken.add(new_name.lower())
            renames[name.lower()] = new_name
            plan.engine_skeleton_renames[name.lower()] = new_name
            plan.engine_skeleton_actions.append(
                (name, "rename", f"name collision -> '{new_name}'"))
            raw = engines_mod.rewrite_engine_skeleton_raw(src_s.raw, type_new=new_name)
        else:
            taken.add(name.lower())
            plan.engine_skeleton_actions.append((name, "add", "new engine skeleton"))
            raw = src_s.raw
        plan.engine_skeleton_raws.append(raw)
        for rel in src_s.anim_files():
            _engine_asset(plan, source, dest, rel, seen_assets,
                          f"animation for engine skeleton '{name}'")
    return renames


_SHOT_PFX = re.compile(r"^([ \t]*)(shot_pfx_front|shot_pfx_back)([ \t]+)(\S+)([^\r\n]*)(\r?\n?)$",
                       re.IGNORECASE)


def _engine_effects(plan: "TransferPlan", dest: Mod, engine: str, raw: str) -> str:
    """``raw`` with each ``shot_pfx_front`` / ``shot_pfx_back`` naming an effect
    set the destination does not declare commented out, and noted on the plan.
    Found on 2026-09-26: DaC's Moria Balrog fires ``fireball_engine_set``,
    which only DaC's descr_artillery_effects.txt has. A destination whose
    effect files cannot be read is not checked."""
    try:
        have = {e.lower() for e in dest.effect_sets}
    except Exception:
        have = set()
    if not have:
        return raw
    out = []
    for line in raw.splitlines(keepends=True):
        m = _SHOT_PFX.match(line)
        if m and m.group(4).lower() not in have:
            plan.engine_effects_dropped.append((engine, m.group(2), m.group(4)))
            out.append(f"{m.group(1)};{m.group(2)}{m.group(3)}{m.group(4)}{m.group(5)}"
                       f" ; not in this mod's effect files (Unit Transfer){m.group(6)}")
        else:
            out.append(line)
    return "".join(out)


def _resolve_engines(plan: "TransferPlan", source: Mod, dest: Mod, unit,
                     opts: "TransferOptions", seen_assets: set) -> None:
    """Plan everything a unit's siege engine needs in the destination."""
    for field_key, filename in ENGINE_FIELDS:
        name = getattr(unit, field_key, "")
        if not name or field_key in plan.base_field_groups:
            continue
        mounted = field_key == "mounted_engine"
        src_blocks = (source.mounted_engine_defs(name) if mounted
                      else source.engine_defs(name))
        if not src_blocks:
            plan.engine_actions.append(
                (name, "missing", f"{filename} - no entry in the source"))
            plan.warnings.append(
                _i18n.msg("eng.transfer.siege_engine_has_no_entry_in", "siege engine '{name}' ({field_key}) has no entry in the source {filename} - the destination will have a dangling engine reference.", name=name, field_key=field_key, filename=filename))
            continue
        dst_blocks = (dest.mounted_engine_defs(name) if mounted
                      else dest.engine_defs(name))
        # one type can span several blocks (per culture / variant): compare and
        # carry the whole set, or the engine only half-exists in the destination
        same = (len(dst_blocks) == len(src_blocks)
                and all(d.content_equals(s) for d, s in zip(dst_blocks, src_blocks)))
        nblocks = (f"{len(src_blocks)} block"
                   f"{'s' if len(src_blocks) > 1 else ''}")
        if dst_blocks and same:
            plan.engine_actions.append(
                (name, "reuse", f"{filename} - identical in destination ({nblocks})"))
            # the same block is not the same files: kirsi held the mangonel's
            # block and not its reference points, and the game refused it
            from . import gamepack
            for b in src_blocks:
                for rel in b.file_refs():
                    if not gamepack.exists(rel, dest):
                        _engine_asset(plan, source, dest, rel, seen_assets,
                                      f"referenced by engine '{name}'")
                # 2026-12-31: and a mesh that is there may still lack its
                # textures: kirsi's mangonel had none, and stood there black
                for rel in b.mesh_refs():
                    for t in _engine_mesh_textures(source, rel) or ():
                        if not gamepack.exists(t, dest):
                            _engine_asset(plan, source, dest, t, seen_assets,
                                          f"texture baked into '{rel}'")
            continue

        final_name = name
        if dst_blocks:
            all_types = set((dest.mounted_engine_file if mounted
                             else dest.engine_file).by_type().keys())
            final_name = engines_mod.unique_engine_name(name, all_types, _tag(source))
            plan.engine_renames[field_key] = final_name
            plan.engine_actions.append(
                (name, "rename", f"{filename} - name collision -> '{final_name}'"))
        else:
            plan.engine_actions.append(
                (name, "add", f"{filename} - new engine ({nblocks})"))

        # skeletons first: their rename map has to be applied to the engine blocks.
        # A mounted engine has no model groups - its `class` line is the skeleton
        # name (see Engine.mounted_skeletons), and it is never renamed.
        skel_names: List[str] = []
        for b in src_blocks:
            for s in (b.mounted_skeletons() if mounted else b.skeletons()):
                if not any(s.lower() == x.lower() for x in skel_names):
                    skel_names.append(s)
        skel_map = _resolve_engine_skeletons(plan, source, dest, skel_names,
                                             seen_assets, allow_rename=not mounted)

        for b in src_blocks:
            raw = engines_mod.rewrite_engine_raw(
                b.raw, type_new=(final_name if final_name != name else None),
                skeleton_map=skel_map)
            raw = _engine_effects(plan, dest, final_name, raw)
            (plan.mounted_engine_raws if mounted else plan.engine_raws).append(raw)
            for p in b.projectiles():
                if not any(p.lower() == x.lower() for x in plan.engine_projectiles):
                    plan.engine_projectiles.append(p)
            # the files the block names...
            for rel in b.file_refs():
                _engine_asset(plan, source, dest, rel, seen_assets,
                              f"referenced by engine '{name}'")
            # ...and the textures baked into each mesh binary. Nothing in the text
            # files names these, so without reading the mesh the engine transfers
            # untextured (or silently wearing the destination's skins).
            for rel in b.mesh_refs():
                texs = _engine_mesh_textures(source, rel)
                if texs is None:
                    continue
                if not texs:
                    plan.warnings.append(
                        _i18n.msg("eng.transfer.no_texture_paths_could_be_read", "no texture paths could be read out of '{rel}' - check the engine's textures manually (convert it with IWTE / open it in Blender or Milkshape).", rel=rel))
                for t in texs:
                    _engine_asset(plan, source, dest, t, seen_assets,
                                  f"texture baked into '{rel}'")
            for rel in b.file_refs() if source.game == "rome" else ():
                for t in _projectile_textures(source, rel):         # a .cas names its sheet the same way
                    _engine_asset(plan, source, dest, t, seen_assets, f"texture of '{rel}'")

    if plan.engine_dest_overrides:
        plan.warnings.append(_i18n.msg(
            "eng.transfer.engine_override_warning_the_engine_references_vanilla",
            "ENGINE OVERRIDE WARNING: the engine references "
            "{overrides_n} vanilla file(s) the SOURCE mod does "
            "not override but the DESTINATION does - the destination's version will "
            "be used and may not match: {names}",
            overrides_n=len(plan.engine_dest_overrides),
            names=", ".join(plan.engine_dest_overrides[:6])
            + (" …" if len(plan.engine_dest_overrides) > 6 else "")))
    if plan.engine_raws or plan.mounted_engine_raws:
        plan.warnings.append(
            _i18n.msg("eng.transfer.engine_import_the_engine_blocks_fire", "ENGINE IMPORT: the engine block's fire_effect, shot_sfx and area_effect references and the crew animation names in its `crew_animations` block are NOT ported - verify they exist in the destination. Its shot_pfx effect sets are checked: one the destination does not declare is commented out."))
    for eng, key, name in plan.engine_effects_dropped:
        plan.warnings.append(
            _i18n.msg("eng.transfer.engine_its_names_the_effect_set", "engine '{eng}': its {key} names the effect set '{name}', which {name2} does not declare, so the line is commented out (the shot plays with no muzzle effect; the game refuses an effect it cannot find). Bring the set across by hand, or point the line at one of the destination's own.", eng=eng, key=key, name=name, name2=dest.name))

    # ship / animal name entries in descr_ship.txt / descr_animals.txt, which this
    # tool does not carry across. Say so rather than silently dropping them.
    for field_key, filename in (("ship", "descr_ship.txt"),
                                ("animal", "descr_animals.txt")):
        val = getattr(unit, field_key, "")
        if val and source.game == "rome":           # the words are the game's own; what they draw is in the file
            ours, theirs = (kb.read_text(p, "latin-1") if p.is_file() else "" for m in (source, dest) for p in [m.game_or(m.data / filename)])
            if ours == theirs:
                continue
        if val and field_key not in plan.base_field_groups:
            plan.warnings.append(
                _i18n.msg("eng.transfer.unit_has_which_names_an_entry", "unit has `{field_key} {val}`, which names an entry in {filename} - that file is NOT transferred; add the entry by hand if the destination lacks it.", field_key=field_key, val=val, filename=filename))


def _resolve_own_voice(plan: "TransferPlan", dest: Mod) -> None:
    """96f: the unit brings its OWN voice entry, and the sounds it names.

    The entry is the unit's ``Unit_Select`` in the SOURCE mod's bank - its name
    call ("Khan's Guard!") and its barks - laid into the same accent and class
    of the destination's bank, the EDU pinned to them as for any copied voice.
    Every ``.wav`` / ``.mp3`` the entry names that the destination plays from
    nowhere (not loose, not in its packs or the game's) is taken out of the
    source's loose files or packs and written loose at the same path; the
    compiled ``events.dat`` / ``.idx`` then go, so the game builds them again
    from the text, as :mod:`unittransfer.voices` does for a name call.
    """
    from . import voices
    src = plan.source
    entry = src.sounds.get(plan.unit_type)
    if entry is None:
        plan.sound_action = "missing"
        plan.sound_detail = (f"'{plan.unit_type}' has no Unit_Select entry in "
                             f"{src.name}'s voice bank, so it has no voice of its own "
                             "to bring (it uses its class's generic barks)")
        plan.warnings.append(plan.sound_detail)
        return
    src_lines = src.sounds.lines[entry.start:entry.end]
    try:
        plan.sound_text = sounds.add_foreign(dest.sounds, plan.resolved_type, src_lines,
                                             entry.accent, entry.voice_class)
    except ValueError as exc:
        plan.sound_action = "missing"
        plan.sound_detail = f"voice entry not written: {exc}"
        plan.warnings.append(plan.sound_detail)
        return
    plan.sound_action = "copy"
    plan.sound_donor = plan.unit_type
    plan.sound_accent = entry.accent
    plan.sound_class = entry.voice_class

    dest_index = voices.pack_index(dest)
    src_index = voices.pack_index(src)
    lost: List[str] = []
    for rel in dict.fromkeys(r.replace("\\", "/") for ev in voices._files(src_lines) for r in ev):
        if voices.loose_path(dest, rel) or rel.lower() in dest_index:
            continue
        raw = voices.sound_bytes(src, rel, src_index)
        if raw is None:
            lost.append(rel)
            continue
        plan.sound_files.append((rel[5:] if rel.lower().startswith("data/") else rel, raw))
    if plan.sound_files:
        plan.sound_compiled = _compiled_sounds(dest)
    if lost:
        plan.warnings.append(_i18n.msg(
            "eng.transfer.own_voice_files_lost",
            "voice: {n} sound file(s) its entry names are in neither mod nor the game, so they stay silent: {files}",
            n=len(lost), files=", ".join(lost[:3])))


def _compiled_sounds(dest: Mod) -> List[str]:
    """The compiled events files of ``dest``: the game plays these, not the
    texts, until they are gone and it builds them again."""
    from . import voices
    sdir = voices._ci(Path(dest.data), "sounds")
    found = [voices._ci(sdir, name) if sdir else None for name in ("events.dat", "events.idx")]
    return [os.path.relpath(got, dest.data).replace("\\", "/") for got in found if got]


def _resolve_weapon_sound(plan: "TransferPlan", source: Mod, dest: Mod, unit, block: str) -> None:
    """132d: the unit's place on the destination's weapon sound lines.

    First by what the block to be written uses (an engine, a shot or a mount
    the destination's listed units use too), then, for a unit the source mod
    itself lists, by the kind of engine or gun."""
    lines = weaponsounds.lists(weaponsounds.read(dest))
    if not lines or plan.resolved_type.lower() in weaponsounds.named(lines):
        return
    written = edu_mod.parse_text(block).units[0]
    found = weaponsounds.places(dest, written, lines)
    if not found and unit.type.lower() in weaponsounds.named(weaponsounds.lists(weaponsounds.read(source))):
        found = weaponsounds.places(dest, unit, lines, home=source)
        if not found:
            plan.warnings.append(_i18n.msg(
                "eng.transfer.weapon_sound_no_place",
                "{unit} has its own weapon sound in {source}, and nothing in {dest}'s {rel} is like it, so its weapon plays the default sound. Add it to a `unit` line there by hand.",
                unit=plan.resolved_type, source=source.name, dest=dest.name, rel=weaponsounds.REL))
    plan.weapon_sounds = [(p.like, p.qualifier) for p in found]
    if found:
        plan.sound_compiled = plan.sound_compiled or _compiled_sounds(dest)


def _resolve_sound(plan: "TransferPlan", dest: Mod) -> None:
    """Decide the transferred unit's voice entry and compose the new voice bank.

    The unit's barks are NOT part of its EDU block: they live in the destination's
    ``export_descr_sounds_units_voice.txt`` as a ``unit <type>`` entry inside one
    accent/class block, and the EDU's ``accent`` / ``voice_type`` are what send the
    game looking in that block. So copying a voice means both halves - an entry
    spliced into the bank, and those two EDU fields pinned to the donor's - which is
    why the composer locks them while a donor is in play.

    Nothing here can fail the transfer: a missing bank or a mute donor downgrades to
    a warning, because a unit with no voice entry still works (it just falls back to
    its class's generic barks).
    """
    opts = plan.options
    mode = (opts.sound_mode or "base").lower()
    # Replacing a unit: "the base's voice" would mean copying the replaced unit's
    # own entry onto itself. It already has it, and its accent/voice_type come
    # across with the rest of its stats, so the sane reading of the default is
    # "leave the voice alone" - picking another unit still works as it does for a
    # base template.
    if plan.replace_type and mode == "base":
        plan.sound_action = "none"
        plan.sound_detail = (f"'{plan.replace_type}' keeps its own voice entry "
                             "(accent and voice_type come across with its stats)")
        return
    if mode == "none" or dest.game == "rome":
        # Rome plays its voices from sounds/events.dat, which its own tools build
        plan.sound_action = "none"
        return
    if not dest.eds_path.exists():
        plan.sound_action = "missing"
        plan.sound_detail = (f"{dest.name} has no data/{sounds.EDS_REL} - no voice "
                             "entry written")
        plan.warnings.append(plan.sound_detail)
        return

    if mode == "own":
        _resolve_own_voice(plan, dest)
        return
    if mode == "base":
        donor_name = opts.base_type or ""
        if not donor_name:
            plan.sound_action = "no_base"
            plan.sound_detail = ("no base unit chosen, so there is no base voice to "
                                 "copy - pick a base unit, choose another unit for the "
                                 "voice, or turn the voice off")
            plan.warnings.append(plan.sound_detail)
            return
    else:
        donor_name = opts.sound_donor or ""
        if not donor_name:
            plan.sound_action = "no_base"
            plan.sound_detail = "no unit chosen to copy the voice from"
            plan.warnings.append(plan.sound_detail)
            return

    bank = dest.sounds
    donor = bank.get(donor_name)
    if donor is None:
        plan.sound_action = "missing"
        plan.sound_detail = (f"'{donor_name}' has no Unit_Select entry in {dest.name}'s "
                             "voice bank, so there is nothing to copy (it uses its "
                             "class's generic barks)")
        plan.warnings.append(plan.sound_detail)
        return

    plan.sound_donor = donor_name
    plan.sound_accent = donor.accent
    plan.sound_class = donor.voice_class
    # Overwriting a unit that already has an entry must MOVE it, not add a second
    # one - two `unit X` lines in the bank and the game reads only the first.
    existing = bank.get(plan.resolved_type)
    try:
        if existing is not None:
            plan.sound_text = sounds.move_unit(bank, plan.resolved_type,
                                               donor.accent, donor.voice_class, donor)
        else:
            plan.sound_text = sounds.add_unit(bank, plan.resolved_type, donor,
                                              donor.accent, donor.voice_class)
    except ValueError as exc:
        plan.sound_action = "missing"
        plan.sound_detail = f"voice entry not written: {exc}"
        plan.warnings.append(plan.sound_detail)
        return
    plan.sound_action = "copy"
    plan.warnings.append(
        _i18n.msg("eng.transfer.voice_copies_s_unit_select_sounds", "voice: '{resolved_type}' copies {donor_name}'s Unit_Select sounds and its EDU accent/voice_type are pinned to {accent}/{voice_class} (the entry only works if both point at the same block).", resolved_type=plan.resolved_type, donor_name=donor_name, accent=donor.accent, voice_class=donor.voice_class))


def _projectiles_from_stat(value: str) -> List[str]:
    """The projectile named by a stat line's field value."""
    parts = [p.strip() for p in value.split(",")]
    if len(parts) > 2 and parts[2] and parts[2].lower() != "no":
        return [parts[2]]
    return []


def _effective_projectiles(unit, opts: TransferOptions, has_base: bool) -> List[str]:
    """Projectile dependencies of the EDU block that will actually be written.

    A base supplies stat lines unless one is overridden. Without a base, the
    source supplies them unless overridden. In both cases dependency planning
    must use the final value, otherwise changing a projectile imports the old
    definition and leaves the edited EDU line dangling.
    """
    out: List[str] = []
    for key in ("stat_pri", "stat_sec", "stat_ter"):
        if key in opts.field_overrides:
            out.extend(_projectiles_from_stat(opts.field_overrides[key]))
            continue
        if not has_base:
            stat = getattr(unit, key, [])
            if len(stat) > 2 and stat[2].strip() and stat[2].strip().lower() != "no":
                out.append(stat[2].strip())
    seen, resolved = set(), []
    for projectile in out:
        key = projectile.lower()
        if key not in seen:
            seen.add(key)
            resolved.append(projectile)
    return resolved


def _follow_soldier_upgrades(plan: "TransferPlan", unit) -> None:
    """Report - never override - an armour-upgrade list that shadows the soldier line.

    An armour-upgrade entry is the model the unit actually wears at that armour
    level, so one naming the source's soldier model puts that model back on
    screen whatever the ``soldier`` line says. The two rows are an independent
    choice and stay one: this only says what the combination will look like.
    """
    if "soldier" not in plan.base_field_groups:
        return
    if "armour_ug_models" in plan.base_field_groups:
        return
    soldier = (unit.soldier_model or "").lower()
    ug = [m.lower() for m in unit.armour_ug_models]
    if not soldier or soldier not in ug:
        return
    who = plan.replace_type or plan.options.base_type
    only = set(ug) == {soldier}
    if only:
        plan.warnings.append(_i18n.msg(
            "eng.transfer.the_soldier_line_comes_from_but_the_armour_only",
            "the soldier line comes from '{who}', but the armour upgrade models "
            "are only '{soldier}' - the source's soldier model."
            " The game renders the upgrade entry for the unit's armour level, so at "
            "that level the unit still looks like '{soldier}'. Set Armour upgrades to "
            "'{who}' as well if that is not what you want.",
            who=who, soldier=soldier))
    else:
        plan.warnings.append(_i18n.msg(
            "eng.transfer.the_soldier_line_comes_from_but_the_armour_still",
            "the soldier line comes from '{who}', but the armour upgrade models "
            "still list '{soldier}', the source's soldier model."
            " The game renders the upgrade entry for the unit's armour level, so at "
            "that level the unit still looks like '{soldier}'. Set Armour upgrades to "
            "'{who}' as well if that is not what you want.",
            who=who, soldier=soldier))


def _check_base_soldier_animations(plan: "TransferPlan", source: Mod, dest: Mod,
                                   unit) -> None:
    """Say so when taking the soldier line from the base CHANGES the animation.

    Taking the base's soldier entry is the safe answer to a missing animation,
    but it is not free: the entry carries the skeletons, so the unit now moves
    the way the base unit moves. A pikeman animated as a swordsman does not
    crash, it just fights wrong, and nothing on screen says why.
    """
    if "soldier" not in plan.base_field_groups or plan.base_unit is None:
        return
    base_model = (getattr(plan.base_unit, "soldier_model", "") or "").strip()
    plan.base_soldier_model = base_model
    src_entry = source.modeldb.get(unit.soldier_model) if unit.soldier_model else None
    dst_entry = dest.modeldb.get(base_model) if base_model else None
    if src_entry is None or dst_entry is None:
        return
    was = [s for s in dict.fromkeys(src_entry.skeletons()) if s]
    now = [s for s in dict.fromkeys(dst_entry.skeletons()) if s]
    if not was or not now or set(was) == set(now):
        return
    plan.soldier_anim_changed = (", ".join(was), ", ".join(now))
    who = plan.replace_type or plan.options.base_type
    plan.warnings.append(
        _i18n.msg("eng.transfer.the_soldier_line_comes_from_so", "the soldier line comes from '{who}', so the unit animates as {soldier_anim_changed} instead of {soldier_anim_changed2}. It will not crash, but it may move and fight unexpectedly in battle - a different animation set means different attack timings and reach.", who=who, soldier_anim_changed=plan.soldier_anim_changed[1], soldier_anim_changed2=plan.soldier_anim_changed[0]))


def base_field_groups_for(opts: TransferOptions) -> List[str]:
    """EDU field groups a base unit supplies, given the include/soldier options.

    Each ``*_from == "base"`` toggle hands that whole group to the base unit.
    ``soldier_from`` covers the soldier line ONLY - ``armour_ug_models`` always
    stays from the transferred unit.
    """
    groups: List[str] = []
    if opts.soldier_from == "base":
        groups.append("soldier")
    if opts.officer_from == "base":
        groups.append("officer")
    if opts.mount_from == "base":
        groups.append("mount")
    if opts.crew_from == "base":
        groups += ["ship", "engine", "mounted_engine", "animal"]
    if opts.upgrade_from == "base":
        groups.append("armour_ug_models")
    return groups


def compose_with_base(unit_raw: str, base_raw: str, groups: List[str],
                      copy_keys=None) -> str:
    """Unit block after inheriting the base's stats plus whole field groups.

    ``copy_keys`` names the stat fields taken from the base - the default set for
    a base template, :data:`edu.REPLACE_COPY_KEYS` when replacing a unit (which
    also hands over the icon-folder pins along with the identity).
    """
    block = edu_mod.apply_base_template(unit_raw, base_raw,
                                        copy_keys or edu_mod.BASE_COPY_KEYS)
    for key in dict.fromkeys(groups):
        block = edu_mod.copy_field_group(block, base_raw, key)
    if edu_mod.soldier_slots(block):       # M2EX: the pools are the armour levels
        for key in ("armour_ug_levels", "armour_ug_models"):
            block = edu_mod.remove_field(block, key)
    return block


UNIT_MODELS = "unit_models"


def _models_dir(mod: Mod) -> str:
    """The folder a mod's battle models are under, which Rome names the other way round."""
    return "models_unit" if mod.game == "rome" else UNIT_MODELS

# Mercenary conventions, verified against DaC (129 merc units) and TATR (2):
# every one of them uses card_pic_dir=mercs + info_pic_dir=merc, and the bmdb
# faction token for a mercenary skin is `merc`.
MERC_ATTR = "mercenary_unit"
MERC_TEX_FACTION = "merc"
MERC_CARD_DIR = "mercs"          # data/ui/units/<dir>
MERC_INFO_DIR = "merc"           # data/ui/unit_info/<dir>


def _folder_tag(mod_name: str) -> str:
    """Filesystem-safe folder name derived from a mod name (for mod_folder mode)."""
    import re
    tag = re.sub(r"[^A-Za-z0-9._-]+", "_", mod_name).strip("_")
    return tag or "transferred"


def _reloc_target(opts: "TransferOptions", source: Mod) -> str:
    """The folder assets get relocated into, or '' when not relocating."""
    if opts.asset_conflict == "mod_folder":
        return f"{_models_dir(source)}/{_folder_tag(source.name)}"
    if opts.asset_conflict == "reroute":
        return _normalize_reroute_dir(opts.asset_reroute_dir, _models_dir(source))
    return ""


def _canon_rel(rel: str, target: str, drops: Tuple[str, ...] = (), top: str = UNIT_MODELS) -> str:
    """Strip our relocation ``target`` prefix so a relocated path compares equal to
    its pre-relocation form. Paths not under ``target`` are returned unchanged.

    ``drops`` are the source folders a reroute leaves out (`_reroute_drops`): a
    source path under one reads the same way, so a rerouted copy still matches."""
    if target:
        p = target + "/"
        if rel.startswith(p):
            return top + "/" + rel[len(p):]
    d = _drop_for(rel, drops)
    if d and d != top:
        return top + "/" + rel[len(d) + 1:]
    return rel


def _drop_for(rel: str, drops) -> str:
    """The folder in ``drops`` that ``rel`` sits under, or ''."""
    low = rel.lower()
    for d in drops:
        if low.startswith(d.lower() + "/"):
            return d
    return ""


def _reroute_drops(rels, top: str = UNIT_MODELS) -> Tuple[str, ...]:
    """The source folders a reroute leaves out, one per top-level folder below
    ``unit_models/``.

    A reroute puts the files IN the folder the user picked. A unit's files sit in
    a couple of trees at once - ``_Units/Umbar/...`` and ``AttachmentSets/...``
    is the usual pair - so for each tree the folder all its files share is
    dropped and only what lies below it is kept: ``_Units/Umbar/x.mesh`` lands as
    ``<pick>/x.mesh``, not ``<pick>/_Units/Umbar/x.mesh``. Two files that would
    then land on the same path keep the whole structure instead (``()`` - nothing
    dropped), which is never wrong, only deeper. Case-insensitive throughout,
    since one modeldb spells the same folder several ways."""
    groups: Dict[str, List[str]] = {}
    files = []
    for rel in rels:
        if not rel or not rel.lower().startswith(top + "/"):
            continue
        parts = rel.replace("\\", "/").split("/")
        files.append(rel)
        if len(parts) > 2:
            groups.setdefault(parts[1].lower(), []).append(parts[:-1])
    drops = []
    for dirs in groups.values():
        common = dirs[0]
        for parts in dirs[1:]:
            n = 0
            while n < min(len(common), len(parts)) and common[n].lower() == parts[n].lower():
                n += 1
            common = common[:n]
        drops.append("/".join(common))
    landed = set()
    for rel in files:
        d = _drop_for(rel, drops)
        key = (rel[len(d) + 1:] if d else rel[len(top) + 1:]).lower()
        if key in landed:
            return ()
        landed.add(key)
    return tuple(drops)


def _canon_sprite(rel: str, tag: str) -> str:
    """Undo `_rename_colliding_sprites` on one path, for comparing entries:
    ``unit_sprites/france_X_<tag>_2_sprite.spr`` reads as
    ``unit_sprites/france_X_sprite.spr``. Anything else is returned unchanged."""
    if not tag or not rel.lower().endswith(".spr"):
        return rel
    import re
    head, _, name = rel.rpartition("/")
    m = re.match(rf"^(.*)_{re.escape(tag)}(?:_\d+)?(_sprite)?\.spr$", name, re.IGNORECASE)
    if not m:
        return rel
    return (head + "/" if head else "") + m.group(1) + (m.group(2) or "") + name[-4:]


def _normalize_reroute_dir(raw: Optional[str], top: str = UNIT_MODELS) -> str:
    """Normalise a user-supplied reroute folder to a clean data-relative path.

    Accepts ``unit_models/Foo``, ``Foo``, backslashes, or a stray ``data/`` prefix,
    and always returns a path under ``unit_models/`` (never escaping it).
    """
    if not raw:
        return ""
    p = str(raw).replace("\\", "/").strip().strip("/")
    if p.lower().startswith("data/"):
        p = p[5:]
    # drop any ".." segments so the target can't escape the mod's data dir
    parts = [seg for seg in p.split("/") if seg and seg != "." and seg != ".."]
    if not parts:
        return ""
    if parts[0].lower() != top:
        parts.insert(0, top)
    if len(parts) == 1:                      # bare "unit_models" is not a target
        return ""
    return "/".join(parts)


def _sheet_ext(mod: Mod) -> str:
    return ".tga.dds" if mod.game == "rome" else ".texture"


def _sprite_sheets(source: Mod, rel: str) -> List[Tuple[Path, str]]:
    """Sheet textures belonging to a ``.spr`` file, as (abs, data-relative) pairs.

    A ``.spr`` is binary and carries no path strings: the game finds its sheets by
    name, ``<spr basename>_000.texture``, ``_001.texture``, ... next to the ``.spr``.
    The modeldb only names the ``.spr``, so without this the unit transfers with
    invisible far-LOD sprites.
    """
    p = Path(rel.replace("\\", "/"))
    folder = source.data / p.parent
    if not folder.is_dir():
        return []
    prefix, ext = (p.stem + "_").lower(), _sheet_ext(source)
    out: List[Tuple[Path, str]] = []
    for f in sorted(folder.iterdir()):
        n = f.name.lower()
        if not (n.startswith(prefix) and n.endswith(ext)):
            continue
        if not n[len(prefix):-len(ext)].isdigit():
            continue
        out.append((f, (p.parent / f.name).as_posix()))
    return out


def _planned_sheets(plan: "TransferPlan", source: Mod, rel: str) -> List[Tuple[Path, str]]:
    """The sheets the plan copies along with the ``.spr`` at ``rel``, as (abs,
    data-relative) pairs. Out of the plan and not the source's folder: a source
    that keeps its sprites in its packs has no folder to look in."""
    prefix, ext = rel.replace("\\", "/")[:-4].lower() + "_", _sheet_ext(source)
    out = []
    for src_abs, r in plan.asset_files:
        low = r.replace("\\", "/").lower()
        if low.startswith(prefix) and low.endswith(ext) and low[len(prefix):-len(ext)].isdigit():
            out.append((src_abs, r))
    return out


def _sprite_set_matches(src_spr: Path, rel: str, sheets: List[Tuple[Path, str]], dest: Mod, dest_rel: str) -> bool:
    """Is ``dest_rel`` in the destination the same sprite as the source's ``rel``?

    The same means the ``.spr`` (read at ``src_spr``) and every one of its
    ``sheets``, byte for byte, under the destination's name. Extra sheets the
    destination has do not count: the ``.spr`` header carries the sheet count, so
    two identical ``.spr`` files read the same number of sheets.
    """
    dst_spr = dest.data / dest_rel
    if not (Path(src_spr).is_file() and dst_spr.is_file()
            and filecmp.cmp(src_spr, dst_spr, shallow=False)):
        return False
    old_stem, new_stem = Path(rel).stem, Path(dest_rel).stem
    for sheet_abs, sheet_rel in sheets:
        other = dst_spr.parent / (new_stem + Path(sheet_rel).name[len(old_stem):])
        if not (other.is_file() and filecmp.cmp(sheet_abs, other, shallow=False)):
            return False
    return True


def _rename_colliding_sprites(plan: "TransferPlan", source: Mod, dest: Mod) -> None:
    """Give a copied sprite a name of its own where the destination has another there.

    A sprite is named after the model it pictures (``<faction>_<model>_sprite``),
    so a model whose name the destination already uses nearly always brings a
    sprite whose path the destination already uses too - for its OWN unit. The
    relocating modes only move files under ``unit_models/``, so the sprite used
    to land on that path: overwriting it re-drew the destination's unit as the
    imported one, and keeping it drew the imported unit as the destination's at
    the far LOD (reported 2026-09-28: an Uruk-hai Crossbow's base armour level
    showed the old unit's sprite while its upgrades, whose names were new,
    looked right).

    The sprite keeps its folder and takes the source's tag, the way a renamed
    model does: ``france_Uruk_Crossbow_sprite`` becomes
    ``france_Uruk_Crossbow_<tag>_sprite``. Its sheets follow, since the game
    finds them by the ``.spr``'s own name and the ``.spr`` holds no names. A name
    that is already the same sprite is reused. Only "overwrite" skips this.
    """
    tag = _tag(source)
    renames: Dict[str, str] = {}
    moved: Dict[str, str] = {}
    for src_abs, rel in plan.asset_files:
        if not rel.lower().endswith(".spr") or rel in renames or not (dest.data / rel).exists():
            continue
        sheets = _planned_sheets(plan, source, rel)
        if _sprite_set_matches(src_abs, rel, sheets, dest, rel):
            continue
        p = Path(rel.replace("\\", "/"))
        stem = p.stem
        core, tail = ((stem[:-len("_sprite")], stem[-len("_sprite"):])
                      if stem.lower().endswith("_sprite") else (stem, ""))
        n = 1
        while True:
            new_rel = (p.parent / f"{core}_{tag}{'' if n == 1 else f'_{n}'}{tail}{p.suffix}").as_posix()
            if new_rel.lower() not in {v.lower() for v in renames.values()} and (
                    not (dest.data / new_rel).exists()
                    or _sprite_set_matches(src_abs, rel, sheets, dest, new_rel)):
                break
            n += 1
        renames[rel] = moved[rel] = new_rel
        for _sheet_abs, sheet_rel in sheets:
            moved[sheet_rel] = (Path(new_rel).parent
                                / (Path(new_rel).stem + Path(sheet_rel).name[len(stem):])).as_posix()
    if not renames:
        return
    plan.asset_files = [(a, moved.get(r, r)) for a, r in plan.asset_files]
    plan.sprite_renames.update(renames)
    # i18n-ok: more is an ellipsis for the other renames, not a plural
    plan.warnings.append(
        _i18n.msg("eng.transfer.sprite_s_renamed_the_destination_has", "{n} sprite(s) renamed: the destination already has a different sprite at that path, which belongs to its own unit ({first}{more}). The added battle_models.modeldb entries point at the new names.", n=len(renames), first=f"{next(iter(renames))} -> {next(iter(renames.values()))}", more=", ..." if len(renames) > 1 else ""))


def _unique_name(base: str, taken: set) -> str:
    if base not in taken:
        return base
    i = 2
    while f"{base}_{i}" in taken:
        i += 1
    return f"{base}_{i}"


def _unique_label(base: str, taken: set, sep: str) -> str:
    """``base``, or ``base<sep>2``, ``base<sep>3``... - the first one not in
    ``taken``. Compared case-insensitively: the game does not tell ``Foo`` and
    ``foo`` apart as a type or a dictionary key."""
    low = {t.lower() for t in taken}
    if base.lower() not in low:
        return base
    i = 2
    while f"{base}{sep}{i}".lower() in low:
        i += 1
    return f"{base}{sep}{i}"


def _dict_owner(dest_units: dict, dictionary: str, unit_type: str) -> str:
    """The destination type, other than ``unit_type``, whose dictionary is
    ``dictionary``, or '' when none is."""
    want = (dictionary or "").lower()
    for t, u in dest_units.items():
        if t != unit_type and (u.dictionary or "").lower() == want:
            return t
    return ""


def _dest_dictionaries(dest: Mod, dest_units: dict) -> set:
    """Every dictionary key the destination already uses: its units' and the
    export_units records, an orphaned record included, since writing a new
    unit over one would hand it someone else's text."""
    out = {u.dictionary for u in dest_units.values() if u.dictionary}
    out.update(dest.loc.entries.keys())
    return out


def _dest_card_dictionaries(dest: Mod) -> set:
    """Every dictionary with a loose unit card (``#<dict>``) or info card
    (``<dict>_info``) in any of the destination's faction folders, whether or
    not a unit still uses it."""
    out = set()
    for base, strip in ((dest.ui_units_dir, lambda s: s[1:] if s.startswith("#") else ""),
                        (dest.ui_unit_info_dir,
                         lambda s: s[:-5] if s.lower().endswith("_info") else "")):
        if not base.is_dir():
            continue
        for fac in base.iterdir():
            if fac.is_dir():
                out.update(d for d in (strip(f.stem) for f in fac.iterdir()) if d)
    return out


def _resolve_eop_target(plan: TransferPlan, unit) -> None:
    """Decide whether the transferred unit becomes an M2TWEOP unit, and where.

    Three things get settled here, and they interact:

    * **Which file the new block goes in.** "auto" mirrors the source unit,
      because an overhaul's EOP unit is EOP for a reason and quietly demoting it
      into the EDU is how a destination silently blows past the 500-unit cap. The
      mirror only holds when the destination actually has an EOP folder - writing
      into a folder the extender is not configured to read makes the unit vanish
      with no error anywhere, which is far worse than landing in the EDU.
    * **What is being replaced.** Overwriting a destination unit that is itself an
      EOP unit rewrites *that unit's* file, not the EDU.
    * **The unit-limit count.** A unit that lands outside export_descr_unit.txt
      does not count against the vanilla cap at all.
    """
    dest, opts = plan.dest, plan.options
    # Replacing has no choice to make: the rewritten block belongs to the replaced
    # unit, so it stays in whichever file that unit already lives in. Moving it
    # would mean deleting a unit from one file and adding it to another - not a
    # replacement, and a silent way to lose an M2TWEOP unit's slot.
    if plan.replace_type:
        replaced = dest.edu.by_type().get(plan.replace_type)
        if replaced is not None and replaced.is_eop:
            plan.eop_replaced = replaced.eop_file
            plan.eop_file = replaced.eop_file
        plan.dest_new_units = 0
        return

    existing = dest.edu.by_type().get(plan.unit_type)
    if plan.unit_conflict and opts.on_conflict == "overwrite" and existing is not None \
            and existing.is_eop:
        plan.eop_replaced = existing.eop_file

    want = (opts.eop_target or "auto").lower()
    if want == "auto":
        want = "eop" if unit.is_eop else "edu"
    if want != "eop":
        return

    if not dest.eop_dirs:
        # Only worth saying out loud when the unit came in as an EOP unit or the
        # user asked for one - otherwise "auto" simply resolved to the EDU.
        plan.warnings.append(
            _i18n.msg("eng.transfer.has_no_m2tweop_unit_folder_configured", "'{name}' has no M2TWEOP unit folder configured, so '{resolved_type}' goes into export_descr_unit.txt instead. Set the mod's EOP folder in Settings to keep it out of the 500-unit cap.", name=dest.name, resolved_type=plan.resolved_type))
        return

    # Overwriting an existing EOP unit reuses its file - a rewrite in place, so
    # the modder's own layout survives the transfer.
    if plan.eop_replaced:
        plan.eop_file = plan.eop_replaced
    else:
        target = eop.new_unit_file(dest, plan.resolved_type)
        if target is None:
            return
        plan.eop_file = str(target)
    plan.dest_new_units = 0                # outside the EDU -> outside the cap


def _from_base_game(plan: "TransferPlan", source: Mod, dest: Mod, rel: str) -> bool:
    """98f: a file the source does not ship, looked for in its base game.

    The game finds such a file in its own ``data/`` or packs, so the source
    unit draws. When the destination is a mod of the same game and reaches the
    file the same way, it needs nothing copied; otherwise the file is read out
    of the game (out of its pack into the cache) and copied like any other.
    False when the base game has not got it either.
    """
    from . import gamepack
    where = gamepack.exists(rel, source)
    if not where:
        return False
    if where == gamepack.MODPACK:
        # the source's own file, kept in its own packs: copied like any other
        path, _w = gamepack.lookup(rel, source)
        if path is None:
            return False
        plan.asset_files.append((path, rel))
        return True
    src_root, dst_root = gamepack.game_root_of(source), gamepack.game_root_of(dest)
    same = (src_root is not None and dst_root is not None
            and os.path.normcase(str(src_root)) == os.path.normcase(str(dst_root)))
    if same and gamepack.exists(rel, dest):
        plan.base_game_assets.append(rel)
        return True
    path, _where = gamepack.lookup(rel, source)
    if path is None:
        return False
    plan.asset_files.append((path, rel))
    return True


def _note_skeletons(plan: "TransferPlan", entry, name: str, dest_skeletons) -> None:
    """Record the body and weapon skeletons ``entry`` names that the
    destination cannot play, against the model ``name``."""
    for skel in entry.skeletons():
        if skel and skel not in dest_skeletons:
            if skel not in plan.missing_skeletons:
                plan.missing_skeletons.append(skel)
            owners = plan.skeleton_models.setdefault(skel, [])
            if name not in owners:
                owners.append(name)
    for skel in dict.fromkeys(entry.weapon_skeletons()):
        if skel not in dest_skeletons:
            if skel not in plan.missing_weapon_skeletons:
                plan.missing_weapon_skeletons.append(skel)
            owners = plan.weapon_skeleton_models.setdefault(skel, [])
            if name not in owners:
                owners.append(name)


def _packed_sprite_sheets(plan: "TransferPlan", source: Mod, dest: Mod, rel: str) -> None:
    """The sheets of a ``.spr`` found in packs, not loose: ``<stem>_000.texture``,
    ``_001``, ... looked up one by one, since a pack cannot be listed like a
    folder. Crusades' Greek Firethrower came across without them and the game
    logged both sheets missing."""
    p = Path(rel.replace("\\", "/"))
    for i in range(100):
        sheet = (p.parent / f"{p.stem}_{i:03d}{_sheet_ext(source)}").as_posix()
        if not _from_base_game(plan, source, dest, sheet):
            break
    else:
        return
    if i == 0:
        plan.warnings.append(
            _i18n.msg("eng.transfer.no_sheet_textures_000_texture_found", "no sheet textures (<name>_000.texture) found next to '{rel}' - far-away sprites may not render.", rel=rel))


def plan_transfer(source: Mod, unit_type: str, dest: Mod,
                  options: Optional[TransferOptions] = None, unit=None) -> TransferPlan:
    if source.game != dest.game:
        raise ModDataError(_i18n.msg("eng.transfer.other_game", "{source} and {dest} are mods of two different games, and their files do not fit each other", source=source.name, dest=dest.name))
    opts = options or TransferOptions()
    picked = unit if isinstance(unit, PickedModels) else None
    if unit is None:
        unit = source.edu.by_type().get(unit_type)
    if unit is None:
        raise KeyError(_i18n.msg("eng.transfer.unit_not_found_in", "unit {unit_type} not found in {name}", unit_type=repr(unit_type), name=source.name))

    plan = TransferPlan(unit_type=unit_type, dictionary=unit.dictionary,
                        source=source, dest=dest, options=opts, picked=picked)
    if picked is None:
        unit = _plain_for(plan, unit, dest)

    # ---- base templating / replacing an existing unit ----
    # Both work the same way - a destination unit supplies the stat fields - and
    # differ in what happens to the identity: a base template writes a NEW unit
    # that inherits the base's numbers, while a replacement takes the destination
    # unit's type, dictionary and icons over as well, so nothing is added at all.
    # `models` mode writes no unit, so there is no identity to inherit and nothing
    # to replace - a base_type left over from a mode the user switched away from
    # is dropped here rather than quietly changing which models get copied.
    models = plan.models_mode
    replacing = (opts.mode or "new").lower() == "replace"
    donor_type = "" if models else ((opts.replace_type if replacing else opts.base_type) or "")
    what = "unit to replace" if replacing else "base unit"
    if donor_type:
        base_unit = dest.edu.by_type().get(donor_type)
        if base_unit is None:
            plan.base_error = f"{what} '{donor_type}' not found in destination"
        elif base_unit.kind() != unit.kind():
            plan.base_error = (f"type mismatch: '{unit_type}' is {unit.kind() or '?'}, "
                               f"{what} '{donor_type}' is {base_unit.kind() or '?'} "
                               f"(the {what} must be the same unit type)")
        else:
            plan.base_unit = base_unit
            if replacing:
                plan.replace_type = base_unit.type
                # 96e5: the same kind can still ride something else - a horse's
                # rider on a camel or an elephant sits wrong and plays the wrong
                # animations, so say so
                rides, was = mount_kind(source, unit), mount_kind(dest, base_unit)
                if rides != was:
                    plan.warnings.append(_i18n.msg(
                        "eng.transfer.mount_differs",
                        "MOUNT DIFFERS: '{unit}' rides {rides} and '{type}' rides {was}. Its riders' animations and the mount's place under them are made for {rides}; check it in battle.",
                        unit=unit_type, type=base_unit.type, rides=rides, was=was))
                plan.warnings.append(
                    _i18n.msg("eng.transfer.replacing_its_edu_block_is_rewritten", "replacing '{type}': its EDU block is rewritten in place, so no unit type and no dictionary entry are added. It keeps its name, description, stats, ownership and era - only the models change.", type=base_unit.type))
                plan.warnings.append(
                    _i18n.msg("eng.transfer.s_previous_battle_models_are_left", "'{type}'s previous battle models are left in battle_models.modeldb (other units may still use them). Use the BMDB Editor's cleanup afterwards if nothing else does.", type=base_unit.type))
            else:
                plan.warnings.append(
                    _i18n.msg("eng.transfer.using_as_stat_base_combat_stats", "using '{donor_type}' as stat base: combat stats, attributes, cost, formation, ownership & era come from it; models/name/icons stay from the transferred unit.", donor_type=donor_type))
    elif replacing:
        plan.base_error = "no destination unit chosen to replace"

    # ---- ownership change -> bmdb texture factions ----
    # A base unit (or an explicit override) rewrites `ownership`. The copied bmdb
    # entries only carry textures for the SOURCE unit's factions, so any new
    # faction would have no skin and the unit fails to show up in game. Record
    # the final faction list so apply can add the missing texture records.
    # Nothing rewrites `ownership` in models mode - no EDU block is written at all
    # - so the entries keep exactly the skins they came with.
    final_own: List[str] = []
    if plan.base_unit is not None:
        final_own = list(plan.base_unit.ownership)
    ov = None if models else opts.field_overrides.get("ownership")
    if ov:
        final_own = [x.strip() for x in ov.split(",") if x.strip()]
    # A mercenary is recruited outside the ownership list, so its bmdb entries
    # need a `merc` skin on top of whatever factions it already covers.
    want_tex = list(final_own)
    if opts.make_mercenary and not models and MERC_TEX_FACTION not in want_tex:
        want_tex.append(MERC_TEX_FACTION)
    if want_tex and not models:
        have = {t.faction for e in (source.modeldb.get(m) for m in unit.model_names())
                if e for t in e.main_textures}
        plan.texture_factions = want_tex
        plan.texture_donor = next((f for f in unit.ownership if f != "slave" and f in have), "")
        missing = [f for f in want_tex if f not in have]
        if missing:
            plan.warnings.append(_i18n.msg(
                "eng.transfer.adding_bmdb_texture_entries_for_cloned_from",
                "adding bmdb texture entries for {factions} (cloned from {donor})",
                factions=", ".join(missing),
                donor=plan.texture_donor or _i18n.msg("eng.transfer.the_models_existing_skin",
                                                      "the model's existing skin")))

    # ---- which destination faction each source faction lands as ----
    _plan_faction_map(plan, source, dest, unit)

    # ---- unit-name conflict ----
    # Replacing settles this by definition: the block written IS the replaced
    # unit's, under its own type and dictionary, so there is nothing to rename,
    # overwrite or skip and nothing is added to the destination's unit count.
    plan.resolved_type = unit_type
    plan.resolved_dict = unit.dictionary
    # Only a NEW dictionary entry can be given a new name: replacing a unit
    # leaves its record alone, and overwriting an existing type writes over a
    # record the destination already had under a name it already uses.
    plan.resolved_name = (opts.new_name or "").strip()
    if models:
        # no unit type is written, so no name can clash and the 500-unit cap is
        # untouched however many entries come across
        plan.unit_conflict = False
        plan.dest_new_units = 0
    elif plan.replace_type:
        plan.resolved_type = plan.base_unit.type
        plan.resolved_dict = plan.base_unit.dictionary
        plan.unit_conflict = False
        plan.dest_new_units = 0
    else:
        dest_units = dest.edu.by_type()
        # A `type` / `dictionary` typed into the fields IS the name written, so
        # the clash check, the name text, the cards and recruitment all go by it
        typed_type = opts.field_overrides.get("type", "").strip()
        typed_dict = opts.field_overrides.get("dictionary", "").strip()
        own_type = typed_type or unit_type
        own_dict = typed_dict or unit.dictionary
        plan.resolved_type, plan.resolved_dict = own_type, own_dict
        type_clash = own_type in dest_units
        plan.dict_conflict = _dict_owner(dest_units, own_dict, own_type)
        plan.unit_conflict = type_clash or bool(plan.dict_conflict)
        if plan.unit_conflict:
            if opts.on_conflict == "overwrite" and not type_clash:
                # Nothing of this type to overwrite: the clash is only the
                # dictionary, and "overwriting" it would rewrite another unit's
                # name and cards. Rename instead.
                opts = dc_replace(opts, on_conflict="rename")
                plan.options = opts
                plan.warnings.append(_i18n.msg(
                    "eng.transfer.dictionary_used_by_renamed",
                    "'{type}' is new to the destination, but its dictionary '{dict}' "
                    "belongs to '{owner}' - renamed instead of overwritten.",
                    type=own_type, dict=own_dict, owner=plan.dict_conflict))
            if opts.on_conflict == "skip":
                plan.skipped = True
                plan.dest_new_units = 0
                return plan
            if opts.on_conflict == "overwrite":
                plan.dest_new_units = 0    # replaces an existing type, no net add
            if opts.on_conflict == "rename":
                want_type = typed_type or (opts.new_type or "").strip() or (
                    own_type + " (copy)" if type_clash else own_type)
                asked_dict = typed_dict or (opts.new_dictionary or "").strip()
                want_dict = asked_dict or (own_dict + "_copy")
                plan.resolved_type = _unique_label(want_type, set(dest_units), " ")
                taken = _dest_dictionaries(dest, dest_units)
                if not asked_dict:
                    # a name the tool picks skips one whose cards are still on
                    # disk: kept, they would show another unit's picture
                    taken |= _dest_card_dictionaries(dest)
                plan.resolved_dict = _unique_label(want_dict, taken, "_")
                for asked, got, what in ((want_type, plan.resolved_type, "type"),
                                         (want_dict, plan.resolved_dict, "dictionary")):
                    if asked != got:
                        plan.warnings.append(_i18n.msg(
                            "eng.transfer.rename_taken_used_instead_type",
                            "the new type '{asked}' is already taken in the "
                            "destination - '{got}' is used instead.",
                            asked=asked, got=got)
                            if what == "type" else _i18n.msg(
                            "eng.transfer.rename_taken_used_instead_dictionary",
                            "the new dictionary '{asked}' is already taken in the "
                            "destination - '{got}' is used instead.",
                            asked=asked, got=got))

    # ---- M2TWEOP: which file the block lands in ----
    if not models:
        _resolve_eop_target(plan, unit)

    # ---- models: dedup / rename / add ----
    # Everything from here to the model loop is about a unit that is being
    # WRITTEN - which groups the base supplies, which secondaries were unticked -
    # and none of it fires in `models` mode: there is no base unit, so
    # base_field_groups stays empty and each of these helpers returns at its own
    # first line. The chosen entries are substituted in below.
    if plan.base_unit is not None:
        plan.base_field_groups = base_field_groups_for(opts)

    # "mount from base", but bring the source's mount anyway: the mount stops
    # being a base group altogether (its model, its EDU line and its
    # descr_mount.txt block all come from the source, exactly as if the box said
    # "source"), and the base's mount is kept only as the animation donor below.
    # A hand-set mount is the mount that will be written, including when the
    # normal mount group comes from a base. Do not import the source unit's old
    # mount merely because the base-animation option is enabled.
    mount_overridden = "mount" in opts.field_overrides
    effective_mount = (unit.mount if models else
                       opts.field_overrides.get("mount", unit.mount) or "").strip()
    import_mount, anim_donor = ((False, None) if mount_overridden else
                                mount_base_import(plan.base_unit, dest, unit, opts))
    if mount_overridden:
        plan.base_field_groups = [g for g in plan.base_field_groups if g != "mount"]
    if import_mount:
        plan.base_field_groups = [g for g in plan.base_field_groups if g != "mount"]
        plan.mount_from_base_import = True
    # …and the same for the officers
    import_off, off_donor = officer_base_import(plan.base_unit, dest, unit, opts)
    if import_off:
        plan.base_field_groups = [g for g in plan.base_field_groups if g != "officer"]
        plan.officer_from_base_import = True

    # `armour_ug_models` shadows the soldier line: the game renders the entry for
    # the unit's armour level, so an upgrade list still naming the SOURCE's soldier
    # model puts that model (and its animations) back into the unit - the Soldier
    # row would have changed nothing at all. Two thirds of the time the list is
    # nothing but the soldier model repeated, and then "from the source" names no
    # model of its own to keep: hand it over with the soldier line. A genuinely
    # different list is the user's to decide, so that one is only reported.
    _follow_soldier_upgrades(plan, unit)

    included, excluded = _secondary_model_names(source, unit, opts,
                                                plan.base_field_groups,
                                                mount_name=effective_mount)
    # `models` mode picks its entries off the unit's own affiliations and the
    # user's tick boxes instead. The include boxes play no part: they answer
    # "which secondaries does the unit still need", which only means anything
    # when a unit is being written - and an entry left unticked here is simply
    # not imported, with nothing left pointing at it, so there is no such thing
    # as an "excluded secondary" either.
    if plan.mount_only:
        excluded = []
        mm = included = source.mount_models(effective_mount) if effective_mount else []
        if not effective_mount:
            plan.option_error = f"'{unit_type}' rides no mount - there is nothing to import"
        elif not mm:
            plan.option_error = (f"mount '{effective_mount}' has no entry (or no model) "
                                 "in the source descr_mount.txt")
    elif models:
        excluded = []
        want = {m.lower() for m in opts.models_only}
        affiliated = model_slots_for(source, unit)
        included = [n for n in affiliated if not want or n in want]
        unknown = sorted(want - set(affiliated))
        if unknown:
            plan.warnings.append(_i18n.msg(
                "eng.transfer.not_battle_models_of_ignored",
                "not battle models of '{unit_type}': {names} - ignored.",
                unit_type=unit_type, names=", ".join(unknown)))
        if not included:
            plan.option_error = ("no battle-model entries chosen - tick at least "
                                 f"one of '{unit_type}'s models to import")
    plan.excluded_secondaries = excluded
    # Which of the copied models IS the soldier line - the one group whose missing
    # animations the Soldier row can make go away (see soldier_skeletons_missing).
    if unit.soldier_model and "soldier" not in plan.base_field_groups:
        plan.soldier_model_name = unit.soldier_model.lower()
    plan.model_slots = model_slots_for(source, unit, plan.base_field_groups,
                                       mount_name=effective_mount)
    _check_base_soldier_animations(plan, source, dest, unit)
    if excluded:
        plan.warnings.append(
            _i18n.msg("eng.transfer.secondary_model_s_excluded_their_edu", "{excluded_n} secondary model(s) excluded; their EDU names are kept and must already exist in the destination.", excluded_n=len(excluded)))
    if plan.base_field_groups:
        taken = [_MODEL_GROUP_NAMES[g] for g in plan.base_field_groups
                 if g in _MODEL_GROUP_NAMES]
        if plan.replace_type:
            plan.warnings.append(_i18n.msg(
                "eng.transfer.kept_from_those_models_already_exist_in",
                "kept from '{replace_type}': {names} - those models "
                "already exist in the destination, so nothing is copied for them.",
                replace_type=plan.replace_type, names=', '.join(taken)))
        else:
            plan.warnings.append(_i18n.msg(
                "eng.transfer.taken_from_base_those_models_already_exist",
                "taken from base '{base_type}': {names} - those models "
                "already exist in the destination, so nothing is copied for them.",
                base_type=opts.base_type, names=', '.join(taken)))

    dest_models = dest.modeldb.by_name()
    # the destination's own skeletons.idx when it has one: its modeldb names
    # what it meant to have, its pack is what the game can play (Phase 79)
    dest_skeletons = animpack.known_skeletons(dest.data, dest.modeldb)
    plan.skeletons_from = dest_skeletons.source
    taken_names = set(dest_models.keys())
    seen_assets: set = set()
    # Content dedup is done in a CANONICAL path space: the default mod_folder /
    # reroute modes relocate texture+mesh paths, so an entry we already copied has
    # rewritten paths and would otherwise never compare equal to the source (or to
    # the same model brought in by another unit in a batch). Canonicalising strips
    # our relocation prefix so identical models match regardless of where they landed.
    # A sprite an earlier transfer renamed (`_rename_colliding_sprites`) is read
    # back under the name it came with, for the same reason.
    reloc_target = _reloc_target(opts, source)
    sprite_tag = _tag(source) if opts.asset_conflict != "overwrite" else ""
    reroute_drops: Tuple[str, ...] = ()
    if opts.asset_conflict == "reroute" and reloc_target:
        seen_paths: List[str] = []
        for nm in included:
            e = source.modeldb.get(nm)
            if e is not None:
                e.content_key_mapped(lambda p: seen_paths.append(p) or p)
        reroute_drops = _reroute_drops((p for p in dict.fromkeys(seen_paths)
                                        if p and not p.startswith(reloc_target + "/")), _models_dir(source))
    canon = lambda p: _canon_sprite(_canon_rel(p, reloc_target, reroute_drops, _models_dir(source)), sprite_tag)

    def ckey(entry):
        return entry.content_key_mapped(canon)

    # canonical content_key -> the dest name already carrying that content. Recognises
    # an identical model under ANY name - e.g. a shared officer added (and renamed) by
    # an earlier unit in a batch; without this each unit re-adds name_tag, name_tag_2…
    dest_by_content: Dict = {}
    for nm, e in dest_models.items():
        dest_by_content.setdefault(ckey(e), nm)

    # the entry a unit being written rides: its owners each need a skin in it
    mount_entries = (source.mount_models(effective_mount)
                     if effective_mount and not models else [])

    for name in included:
        entry = source.modeldb.get(name)
        if entry is None:
            plan.missing_models.append(name)
            continue

        key = ckey(entry)
        alt = dest_by_content.get(key)
        if alt is None and source.game == "rome":
            # its models name their own sheet beside them, and they are about to move
            entry = rome.with_sheet(source, entry)
            key = ckey(entry)
            alt = dest_by_content.get(key)
        if name in mount_entries:
            dressed = _mount_owner_skins(plan, source, unit, entry)
            if alt is not None:
                _mount_skin_reused(plan, dest_models[alt])
            elif dressed is not entry:
                entry = dressed
                key = ckey(entry)
                alt = dest_by_content.get(key)
                if alt is not None:
                    plan.mount_skin_rows = []       # an earlier transfer settled it
        if alt is not None:
            # identical content already in the destination (same OR different name) -
            # point the EDU/mount refs at it and copy nothing.
            if alt != name:
                plan.model_renames[name] = alt
                plan.model_actions.append(ModelAction(name, "reuse_identical", alt,
                                          f"identical content already present as '{alt}'"))
            else:
                plan.model_actions.append(ModelAction(name, "reuse_identical", name,
                                                      "identical incl. filenames"))
            # reused is not proof it plays: kirsi held the Firethrower's models
            # and not the base game's pack its skeleton
            _note_skeletons(plan, entry, alt, dest_skeletons)
            continue
        if name in dest_models:                  # same name, DIFFERENT content
            new_name = _unique_name(name + "_" + _tag(source), taken_names)
            taken_names.add(new_name)
            plan.model_renames[name] = new_name
            plan.add_entries.append((new_name, entry))
            plan.model_actions.append(ModelAction(name, "rename", new_name,
                                                  "name collision, different content"))
            dest_by_content.setdefault(key, new_name)
        else:
            taken_names.add(name)
            plan.add_entries.append((name, entry))
            plan.model_actions.append(ModelAction(name, "add", name))
            dest_by_content.setdefault(key, name)

        _note_skeletons(plan, entry, name, dest_skeletons)

        # assets for this model
        for rel in entry.mesh_files() + entry.texture_files():
            # one file however the entry spells it (modeldb.path_key): copied
            # once, and every row that names it rewritten with it
            rel = rel.replace("\\", "/")
            if modeldb.path_key(rel) in seen_assets:
                continue
            seen_assets.add(modeldb.path_key(rel))
            src_abs = source.data / rel
            if src_abs.exists():
                plan.asset_files.append((src_abs, rel))
                # nor does anything name the PBR files M2EX reads beside a texture
                for pbr in modeldb.pbr_beside(rel):
                    if modeldb.path_key(pbr) not in seen_assets and (source.data / pbr).is_file():
                        seen_assets.add(modeldb.path_key(pbr))
                        plan.asset_files.append((source.data / pbr, pbr))
                # a .spr also needs its sheet textures, which nothing references
                if rel.lower().endswith(".spr"):
                    sheets = _sprite_sheets(source, rel)
                    for sheet_abs, sheet_rel in sheets:
                        if modeldb.path_key(sheet_rel) in seen_assets:
                            continue
                        seen_assets.add(modeldb.path_key(sheet_rel))
                        plan.asset_files.append((sheet_abs, sheet_rel))
                    if not sheets:
                        plan.warnings.append(
                            _i18n.msg("eng.transfer.no_sheet_textures_000_texture_found", "no sheet textures (<name>_000.texture) found next to '{rel}' - far-away sprites may not render.", rel=rel))
            elif _from_base_game(plan, source, dest, rel):
                if rel.lower().endswith(".spr"):
                    _packed_sprite_sheets(plan, source, dest, rel)
            else:
                plan.missing_assets.append(rel)

    _mount_skin_warnings(plan)

    # the mount was brought across on a base unit's ticket - its animations are
    # the one thing the destination may not have, so they come from the base's
    if plan.mount_from_base_import:
        _apply_mount_anim_donor(plan, source, dest, unit, anim_donor)
    if plan.officer_from_base_import:
        _apply_officer_anim_donor(plan, source, dest, unit, off_donor)

    # ---- 83: bring the animations the destination lacks ----
    if opts.bring_animations:
        _plan_anim_port(plan, source, dest)

    # ---- mount definition (descr_mount.txt) ----
    # The EDU's `mount` field names a block here, and that block's `model` field
    # names the modeldb entry (copied above). Without the block the destination
    # has a dangling mount reference and the unit never shows up in game.
    if (effective_mount and "mount" not in plan.base_field_groups
            and (plan.mount_only or not models)):
        src_m = source.mount_def(effective_mount)
        if src_m is None:
            plan.mount_action = "missing"
            plan.warnings.append(
                _i18n.msg("eng.transfer.mount_has_no_entry_in_the", "mount '{mount}' has no entry in the source descr_mount.txt", mount=effective_mount))
        else:
            dst_m = dest.mount_def(effective_mount)
            # the same mount already in the destination under any name (an
            # earlier transfer's renamed copy, its model renamed with it) is
            # reused: each run used to append another copy, and the game drew
            # such units' mounts invisible
            as_added = mounts._parse_block(mounts.rewrite_mount_raw(src_m.raw, model_map=plan.model_renames))
            # two of Rome's mounts can be the same lines and another horse
            other = source.game == "rome" and src_m.model.lower() in plan.model_renames
            twin = next((m for m in dest.mount_file.mounts
                         if (m.content_equals(src_m) and not other) or m.content_equals(as_added)), None)
            if dst_m is not None and dst_m.content_equals(src_m) and not other:
                plan.mount_action = "reuse"
                plan.mount_name = dst_m.type
            elif twin is not None:
                plan.mount_action = "reuse"
                plan.mount_name = twin.type
                if twin.type.lower() != effective_mount.lower():
                    plan.mount_rename = (effective_mount, twin.type)
            elif dst_m is not None:
                new_name = mounts.unique_mount_name(
                    effective_mount, dest.mount_file.by_type(), _tag(source))
                plan.mount_action = "rename"
                plan.mount_name = new_name
                plan.mount_rename = (effective_mount, new_name)
                plan.mount_raw = mounts.rewrite_mount_raw(
                    src_m.raw, type_new=new_name, model_map=plan.model_renames)
            else:
                plan.mount_action = "add"
                plan.mount_name = effective_mount
                plan.mount_raw = mounts.rewrite_mount_raw(
                    src_m.raw, model_map=plan.model_renames)
            if plan.mount_raw and source.game == "rome" and not src_m.model:
                _chariot(plan, source, dest, src_m)
            elif plan.mount_raw and not opts.include_mount and not plan.mount_only:
                plan.warnings.append(
                    _i18n.msg("eng.transfer.mount_definition_is_being_added_but", "mount definition '{mount_name}' is being added but its model '{model}' was excluded - that model must already exist in the destination.", mount_name=plan.mount_name, model=src_m.model))

    # ---- siege engine (descr_engines.txt + descr_engine_skeleton.txt) ----
    # Resolved BEFORE projectiles so the engine's own `attack_stat` projectiles are
    # part of the same resolution (and share its rename decisions).
    if opts.include_engine and not models:
        _resolve_engines(plan, source, dest, unit, opts, seen_assets)

    # ---- projectile definitions (descr_projectile.txt) ----
    # A missile unit's stat lines name a projectile defined in
    # descr_projectile.txt. When a base unit supplies the stats, the projectile is
    # the base's (already in the destination), so we only port projectiles when the
    # unit keeps its own stats. An engine's projectiles come along regardless: the
    # engine block is copied verbatim and would otherwise dangle. Effects are NOT
    # ported: any effect-set the destination lacks becomes a harmless placeholder.
    if opts.include_projectile and not models:
        wanted_projectiles = _effective_projectiles(unit, opts,
                                                    plan.base_unit is not None)
        wanted_projectiles += plan.engine_projectiles
        _resolve_projectiles(plan, source, dest, wanted_projectiles, opts)

    # a projectile was renamed on collision -> repoint the engine's attack_stat lines
    if plan.projectile_renames:
        for bucket in (plan.engine_raws, plan.mounted_engine_raws):
            for i, raw in enumerate(bucket):
                bucket[i] = engines_mod.rewrite_engine_raw(
                    raw, projectile_map=plan.projectile_renames)

    # ---- relocation: reroute / mod_folder ----
    # Move every copied mesh/texture under a target folder (mod_folder keeps its
    # structure below unit_models/, reroute only what is below the unit's own
    # folder), so nothing can collide with the destination's files.
    # The bmdb path strings are rewritten to match at apply time via path_map.
    if opts.asset_conflict in ("reroute", "mod_folder"):
        target = reloc_target
        if not target:
            plan.option_error = ("no reroute folder chosen - pick or type a folder "
                                 "under unit_models/ (e.g. unit_models/MyFolder)")
        else:
            plan.reroute_dir = target
            # mod_folder keeps everything below unit_models/; a reroute drops the
            # folders the unit's files share, so they land IN the picked folder
            # rather than in <picked>/_Units/<source folder>/.
            drops: Tuple[str, ...] = ()
            top = _models_dir(source)
            if opts.asset_conflict == "reroute":
                drops = _reroute_drops((rel for _a, rel in plan.asset_files
                                        if not rel.startswith(target + "/")), top)
            remapped: List[Tuple[Path, str]] = []
            skipped_outside = 0
            for src_abs, rel in plan.asset_files:
                if (rel.lower().startswith(top + "/")
                        and not rel.startswith(target + "/")):
                    cut = len(_drop_for(rel, drops) or top) + 1
                    new_rel = f"{target}/{rel[cut:]}"
                    plan.path_map[rel] = new_rel
                    remapped.append((src_abs, new_rel))
                else:
                    # outside unit_models/ (e.g. sprites) - cannot be relocated safely
                    if not rel.lower().startswith(top + "/"):
                        skipped_outside += 1
                    remapped.append((src_abs, rel))
            plan.asset_files = remapped
            plan.warnings.append(
                _i18n.msg("eng.transfer.assets_relocated_to_file_s_the", "assets relocated to '{target}/' ({path_map_n} file(s)); the added battle_models.modeldb entries point at the new paths.", target=target, path_map_n=len(plan.path_map)))
            if skipped_outside:
                plan.warnings.append(
                    _i18n.msg("eng.transfer.file_s_outside_were_left_where", "{skipped_outside} file(s) outside {UNIT_MODELS}/ were left where they are (only unit_models paths can be relocated).", skipped_outside=skipped_outside, UNIT_MODELS=top))

    # ---- sprites: a different one already at the same path gets a name of its own ----
    if opts.asset_conflict != "overwrite":
        _rename_colliding_sprites(plan, source, dest)

    # ---- icons ----
    # Without merc_icons, every faction the unit ends up owned by needs its OWN
    # copy of the card/info file (the game looks in ui/units/<player's faction>/,
    # not just wherever the source happened to keep it) - this is what a unit
    # shared between several factions (e.g. two factions both fielding the same
    # mercenary-flavoured troop) needs, and it's also what makes an ownership
    # change (base template / `ownership` override) land the icon where the
    # destination faction will actually look, instead of pinning *_pic_dir back
    # at the source's folder. The mercs/merc fallback folder is always included
    # too, since a unit with `mercenary_unit` set (already, or via make_mercenary)
    # falls back to it whenever *_pic_dir isn't pinned.
    # Replacing an existing unit leaves its cards alone unless asked: the point of
    # the mode is usually "give this unit better models", and the unit already has
    # a card that matches its name. Each is opted into on its own, because a new
    # model often wants a new unit card while the info card still reads correctly.
    # A card belongs to a UNIT - the game finds it by the unit's dictionary name -
    # so `models` mode has nowhere to put one and copies none.
    src_own = [f for f in dict.fromkeys(plan.faction_map.get(o.lower(), o)
                                        for o in unit.ownership) if f]
    final_ownership = ([f for f in final_own if f != "slave"] or final_own
                       or [f for f in src_own if f != "slave"] or src_own
                       or [f for f in unit.ownership if f != "slave"] or list(unit.ownership))
    if source.game == "rome" and plan.faction_map and not src_own and not final_own:
        final_ownership = ["slave"]             # every owner left out: the rebels' (_map_block_factions)
    want_card = (not models) and (opts.import_card if plan.replace_type else True)
    want_info = (not models) and (opts.import_info_card if plan.replace_type else True)
    card = source.find_unit_card(unit) if want_card else None
    info = source.find_unit_info(unit) if want_info else None
    # A rename conflict points the EDU/loc entry at `resolved_dict`, and the game
    # looks up the card/info card BY THAT DICTIONARY NAME (`#<dict>.tga` /
    # `<dict>_info.tga`) - so a renamed unit's icons must land under the NEW name,
    # not the source's filename, or they'd silently fail to show in-game (and a
    # stale conflict would be reported against the old unit's icon instead).
    dict_renamed = plan.resolved_dict != unit.dictionary
    for kind, icon, pic_dir_key, merc_folder, base_dir, stem_fmt in (
            ("card", card, "card_pic_dir", MERC_CARD_DIR, "ui/units", "#{}"),
            ("info", info, "info_pic_dir", MERC_INFO_DIR, "ui/unit_info", "{}_info")):
        if icon is None:
            continue
        fname = (stem_fmt.format(plan.resolved_dict) + icon.suffix) if dict_renamed else icon.name
        if opts.merc_icons:
            # a mercenary's icons live in the merc folders only, pinned with *_pic_dir
            plan.icon_dir_overrides[pic_dir_key] = merc_folder
            plan.icon_files.append((icon, f"{base_dir}/{merc_folder}/{fname}"))
        else:
            # one copy per owning faction, plus the mercs/merc fallback - no
            # *_pic_dir pin needed since every faction finds its own copy.
            # Each faction's copy is ITS OWN card where the source has one: a
            # unit drawn per faction (musketeers for England and France) has a
            # card per folder, and copying the first one found everywhere gave
            # every faction England's.
            find = source.find_unit_card if kind == "card" else source.find_unit_info
            for folder in dict.fromkeys(final_ownership + [merc_folder]):
                src_fac = plan.faction_source.get(folder, folder)
                own = find(unit, src_fac) if src_fac != merc_folder else None
                plan.icon_files.append((own or icon, f"{base_dir}/{folder}/{fname}"))
        # M2EX: a picture for each armour level, beside the unit's own
        folders = [merc_folder] if opts.merc_icons else list(dict.fromkeys(final_ownership + [merc_folder]))
        for name in unit.armour_ug_card if kind == "card" else unit.armour_ug_info:
            stem = f"#{name}" if kind == "card" else name
            dirs = unit.card_dirs() if kind == "card" else unit.info_dirs()
            base = source.data / base_dir
            pic = next((p for d in dirs for p in [base / d / f"{stem}.tga"] if p.is_file()), None)
            if pic is None:
                plan.warnings.append(_i18n.msg(
                    "eng.transfer.no_tier_picture", "no picture {name} found in the source for one of its armour levels",
                    name=f"{base_dir}/<faction>/{stem}.tga"))
                continue
            for folder in folders:
                own = base / plan.faction_source.get(folder, folder) / pic.name
                row = (own if own.is_file() else pic, f"{base_dir}/{folder}/{pic.name}")
                if row[1] not in {rel for _src, rel in plan.icon_files}:
                    plan.icon_files.append(row)
    if card is None and want_card:
        plan.warnings.append(_i18n.msg("eng.transfer.no_unit_card_icon_found_in", "no unit card icon found in source"))
    if info is None and want_info:
        plan.warnings.append(_i18n.msg("eng.transfer.no_unit_info_icon_found_in", "no unit info icon found in source"))
    if plan.replace_type and not (want_card and want_info):
        kept = ("its unit card and info card" if not (want_card or want_info)
                else "its info card" if want_card else "its unit card")
        plan.warnings.append(_i18n.msg("eng.transfer.keeps_the_sources_is_not_copied", "'{replace_type}' keeps {kept} - the source's is not copied over it.", replace_type=plan.replace_type, kept=kept))

    # ---- mercenary ----
    if opts.make_mercenary and not models:
        plan.mercenary = True
        plan.warnings.append(
            _i18n.msg("eng.transfer.mercenary_attribute_attribute_added_bmdb_entries", "mercenary attribute: '{MERC_ATTR}' attribute added, bmdb entries get a '{MERC_TEX_FACTION}' skin.", MERC_ATTR=MERC_ATTR, MERC_TEX_FACTION=MERC_TEX_FACTION))
        plan.warnings.append(
            _i18n.msg("eng.transfer.mercenary_to_actually_recruit_it_add", "mercenary: to actually recruit it, add a pool entry in data/world/maps/campaign/imperial_campaign/descr_mercenaries.txt - this tool does not write that file."))
    if opts.merc_icons and not models:
        plan.merc_icons = True
        plan.warnings.append(
            _i18n.msg("eng.transfer.mercenary_icons_card_info_card_go", "mercenary icons: card/info card go to ui/units/{MERC_CARD_DIR}/ + ui/unit_info/{MERC_INFO_DIR}/ (pinned via card_pic_dir/info_pic_dir).", MERC_CARD_DIR=MERC_CARD_DIR, MERC_INFO_DIR=MERC_INFO_DIR))

    # ---- voice bank ----
    if not models:
        _resolve_sound(plan, dest)

    # ---- asset name/path conflicts (byte comparison) ----
    # For every file we'd copy, if the destination already has a file with the
    # same name AND path, byte-compare them so the user can choose whether a
    # differing file should be overwritten or the destination's kept.
    def scan_conflict(src_abs: Path, rel: str, kind: str):
        dst_abs = dest.data / rel
        if not dst_abs.exists():
            return
        try:
            s_size = src_abs.stat().st_size
            d_size = dst_abs.stat().st_size
        except OSError:
            return
        # cheap check first: differing sizes can't be identical
        identical = s_size == d_size and filecmp.cmp(src_abs, dst_abs, shallow=False)
        plan.asset_conflicts.append(
            AssetConflict(rel=rel, identical=identical, src_size=s_size,
                          dst_size=d_size, kind=kind))

    engine_rels = {r.lower() for r in plan.engine_assets}
    effect_rels = {r.lower() for r in plan.effect_assets}
    for src_abs, rel in plan.asset_files:
        kind = ("engine" if rel.lower() in engine_rels
                # "effect" is not one of the modes, so an effect file follows the
                # ordinary asset rule - which is right: it sits outside
                # unit_models/ but it is not an engine's baked-in mesh either.
                else "effect" if rel.lower() in effect_rels
                else "mesh" if rel.lower().endswith(".mesh") else "texture")
        scan_conflict(src_abs, rel, kind)
    for src_abs, rel in plan.icon_files:
        scan_conflict(src_abs, rel, "icon")

    # An imported card lands on the replaced unit's OWN card - same folder, same
    # `#<dict>.tga` name - so keeping the destination's file means the import
    # writes nothing at all. Say so rather than reporting a copy that won't happen.
    if plan.replace_type and plan.icon_files and opts.icon_conflict != "overwrite":
        if any(c.kind == "icon" and not c.identical for c in plan.asset_conflicts):
            plan.warnings.append(
                _i18n.msg("eng.transfer.the_imported_card_s_would_replace", "the imported card(s) would replace '{replace_type}'s own files, but the icon rule is set to keep the destination's - nothing would be written. Choose 'overwrite' under Unit card / info icons.", replace_type=plan.replace_type))

    diff_conflicts = [c for c in plan.asset_conflicts if not c.identical]
    if diff_conflicts:
        plan.warnings.append(
            _i18n.msg("eng.transfer.asset_file_s_already_exist_in", "{diff_conflicts_n} asset file(s) already exist in the destination with DIFFERENT content - choose overwrite or keep-existing before applying.", diff_conflicts_n=len(diff_conflicts)))
    diff_engine = [c for c in diff_conflicts if c.kind == "engine"]
    if diff_engine:
        keeping = opts.engine_conflict != "overwrite"
        engine_names = ", ".join(c.rel for c in diff_engine[:6]) + (" …" if len(diff_engine) > 6 else "")
        if keeping:
            plan.warnings.append(_i18n.msg(
                "eng.transfer.siege_engine_file_s_exist_in_the_destination_keeping",
                "{diff_engine_n} SIEGE-ENGINE file(s) exist in the destination with "
                "different content: {names}"
                ". Keeping the destination's versions (the engine may render with the "
                "destination's skin) - engine files cannot be relocated because each "
                "mesh has its texture paths baked into the binary.",
                diff_engine_n=len(diff_engine), names=engine_names))
        else:
            plan.warnings.append(_i18n.msg(
                "eng.transfer.siege_engine_file_s_exist_in_the_destination_overwriting",
                "{diff_engine_n} SIEGE-ENGINE file(s) exist in the destination with "
                "different content: {names}"
                ". OVERWRITING them, which also re-skins the destination's OWN engines "
                "that share these files.",
                diff_engine_n=len(diff_engine), names=engine_names))

    # the block the unit will be written as, composed once now so the plan can
    # say which factions it leaves out (the apply composes it again)
    _map_skins(plan)
    if not models and not plan.base_error and not plan.skipped:
        try:
            block = _build_unit_block(plan, unit)
            _resolve_weapon_sound(plan, source, dest, unit, block)
            _plan_banners(plan, source, dest, block)
            if plan.options.own_skins_only:
                _plan_own_skins(plan, block)
            if plan.options.set_recruitment and not plan.replace_type:
                _plan_recruitment(plan, source, dest, block)
        except Exception as exc:          # the composer's own errors surface at apply
            log.debug("plan: the unit block did not compose: %s", exc)

    return plan


def _chariot(plan: TransferPlan, source: Mod, dest: Mod, mount) -> None:
    """Rome's chariot has no model of its own but its body, ``lod <file>, <distance>`` out of
    ``models_unit/``, and a team of another mount (``horse_type``), which is the destination's."""
    of = lambda key: [ln.split(";")[0].split(None, 1)[1].strip() for ln in mount.raw.splitlines()              # noqa: E731
                      if ln.split(None, 1)[:1] == [key] and len(ln.split(";")[0].split(None, 1)) > 1]
    own = []
    for name in of("lod"):
        rel = f"models_unit/{name.split(',')[0].strip()}"
        if (source.data / rel).is_file():
            own.append(rel)
            plan.asset_files += [(source.data / r, r) for r in [rel, *_projectile_textures(source, rel)] if (source.data / r).is_file()]
        elif not _from_base_game(plan, source, dest, rel):
            plan.missing_assets.append(rel)
    team = [h for h in of("horse_type") if dest.mount_def(h) is None]
    if team:
        plan.warnings.append(_i18n.msg("eng.transfer.rome_chariot_team", "CHARIOT: it is drawn by '{horse}', which the destination has no mount of; bring a unit that rides it first", horse=", ".join(team)))
    if own and source.root != source.rome_root:
        plan.warnings.append(_i18n.msg("eng.transfer.rome_chariot_body", "CHARIOT: its body ({files}) is the mod's own, and Rome names it without a folder. It is copied; check in the game that it is drawn.", files=", ".join(own)))


def _tag(mod: Mod) -> str:
    """Short lowercase tag from a mod name for rename suffixes."""
    import re
    letters = re.sub(r"[^a-z0-9]", "", mod.name.lower())
    return letters[:4] or "src"


# --------------------------------------------------------------------------
def _plan_banners(plan: TransferPlan, source: Mod, dest: Mod, block: str) -> None:
    """92d: every ``banner`` line naming a banner the destination has not got.

    It used to be copied as it was, and Health found it afterwards. Now the
    plan says which, and ``options.banner_mode`` decides: ``port`` (the
    default) brings the source's banner into the destination's
    ``descr_banners_new.xml`` with 65's reader, its rows cut to the destination's
    factions and one added for each owner that has none, and copies the files it
    names that the source ships; ``swap`` puts ``main_cavalry`` or
    ``main_infantry`` in its place by category (a holy banner becomes the
    crusade one, a unit banner's line goes), which is what another import
    tool always does. A banner the source file does not declare either is
    swapped whatever the mode: there is nothing to port.
    """
    lines = [(k.lower(), n) for k, n in banners_mod._BAN.findall(block)]
    if not lines:
        return
    dst_path, src_path = dest.data / banners_mod.REL, source.data / banners_mod.REL
    if not dst_path.is_file():
        return                          # nothing declared at all: not ours to judge
    try:
        dst_text = kb.read_text(dst_path, banners_mod.ENCODING)
        src_text = kb.read_text(src_path, banners_mod.ENCODING) if src_path.is_file() else ""
    except OSError:
        return
    have = banners_mod.declared(dst_text)
    unit = edu_mod._parse_block(block)
    owners = [o.strip().lower() for o in unit.ownership if o.strip()]
    mode = getattr(plan.options, "banner_mode", "port")
    text = dst_text
    for kind, name in lines:
        if name.lower() in {n.lower() for n in have.get(kind, [])}:
            continue
        ported, why = False, ""
        if mode == "port" and src_text:
            try:
                new, paths = banners_mod.port_banner(src_text, text, kind, name, owners,
                                                     banners_mod._roster(dest))
            except banners_mod.BannerError as e:
                why = e.message
            else:
                text, ported = new, True
                ships = []
                for rel in paths:
                    src_abs = source.data / rel
                    if src_abs.is_file() and not (dest.data / rel).exists():
                        plan.asset_files.append((src_abs, rel))
                        ships.append(rel)
                plan.banner_actions.append((kind, name, "port", _i18n.msgN(
                    "eng.transfer.banner_ported", len(ships),
                    "into the destination's banner file, with {count} file of its own",
                    "into the destination's banner file, with {count} files of its own")))
        if not ported:
            to = banners_mod.swap_for(kind, unit.category or "", have)
            plan.banner_swaps[(kind, name.lower())] = to
            plan.banner_actions.append((kind, name, "swap" if to else "drop",
                                        f"{to} ({why})" if why and to else why or to))
    if text != dst_text:
        plan.banner_text = text


_FACS = re.compile(r"factions\s*\{([^}]*)\}", re.I)


def _narrow_factions(req: str, owners: List[str], fill: bool) -> Optional[str]:
    """A pool's clause with its ``factions { }`` held to ``owners``.

    ``None`` when the clause names factions and none of them is an owner and
    ``fill`` is off (the pool is for somebody else); with ``fill`` such a list
    becomes the owners. A clause with no factions list is given one."""
    owned = {o.lower() for o in owners}
    m = _FACS.search(req or "")
    if not m:
        head = "factions { " + ", ".join(owners) + ", }"
        return head + (f"  and {req.strip()}" if (req or "").strip() else "")
    named = [f.strip() for f in re.split(r"[\s,]+", m.group(1)) if f.strip()]
    keep = [f for f in named if f.lower() in owned]
    if not keep:
        if not fill:
            return None
        keep = list(owners)
    return req[:m.start()] + "factions { " + ", ".join(keep) + ", }" + req[m.end():]


def _plan_recruitment(plan: TransferPlan, source: Mod, dest: Mod, block: str) -> None:
    """92b: recruit pools for the transferred unit, written with it.

    Two kinds, as another import tool does it behind the same tick:

    * **a renamed copy of a unit the destination already has** (the collision
      rename) gets a copy of each of the original's pools in the destination
      whose factions include one of its owners, the list narrowed to them
      (with ``recruit_as``, the pools that name that faction instead);
    * **a new unit** goes into each building level that recruits it in the
      source, where the destination has a line and level of that name, for its
      owners.

    Through the Recruitment tab's own writer (``buildings.plan_edit``), so the
    lines are what that tab would write; one job, one Undo with the rest.
    Whatever is left is said: the unit trains nowhere until a pool is added.
    """
    from . import buildings as bld
    owners = [o.strip() for o in edu_mod._parse_block(block).ownership
              if o.strip() and o.strip().lower() != "all"]
    new_type = plan.resolved_type or plan.unit_type
    if not owners or not rome.or_game(dest, dest.edb_path).exists():
        return
    once = rome.is_rome(dest)       # Rome's `recruit "Unit" <exp>`, which has no pool
    renamed = new_type != plan.unit_type and any(
        u.type == plan.unit_type for u in dest.edu.units)
    ops: Dict[Tuple[str, str], list] = {}
    seen = set()

    def add(line: str, level: str, pool, req: str) -> None:
        key = (line, level, req)
        if key in seen:
            return
        seen.add(key)
        new = bld.RecruitPool(unit=new_type, initial=pool.initial, per_turn=pool.per_turn,
                              maximum=pool.maximum, experience=pool.experience,
                              requires=req, quoted=True, once=once)
        ops.setdefault((line, level), []).append(
            {"line": None, "keyword": "recruit" if once else "recruit_pool", "args": new.to_args(),
             "requires": req, "delete": False})
        plan.recruit_pools.append((line, level, req))

    if renamed:
        for bl_ in dest.edb.buildings:
            for blk in bl_.blocks:
                for pool in blk.recruits:
                    if pool.unit != plan.unit_type:
                        continue
                    stand_in = plan.options.recruit_as
                    req = _narrow_factions(pool.requires, [stand_in] if stand_in else owners, fill=False)
                    if req is not None and stand_in:
                        req = _narrow_factions(req, owners, fill=True)
                    if req is not None:
                        add(bl_.name, blk.name, pool, req)
    else:
        try:
            src_edb = source.edb
        except Exception:
            src_edb = None
        for bl_ in (src_edb.buildings if src_edb else []):
            for blk in bl_.blocks:
                for pool in blk.recruits:
                    if pool.unit != plan.unit_type:
                        continue
                    dl = dest.edb.get(bl_.name)
                    if dl is None and bl_.name not in plan.recruit_missing_lines:
                        plan.recruit_missing_lines.append(bl_.name)
                    if dl is None or dl.level(blk.name) is None:
                        continue
                    add(bl_.name, blk.name, pool,
                        _narrow_factions(pool.requires, owners, fill=True))
    if not ops:
        plan.recruit_none = _i18n.msg(
            "eng.transfer.recruit_none",
            "NOT RECRUITABLE: {unit} has no pool the destination can take ({why}), so it trains nowhere until one is added on its Recruitment tab.",
            unit=new_type,
            why=("none of the original's pools names one of its owners" if renamed
                 else "no building level that recruits it in the source has a level of that name here"))
        plan.warnings.append(plan.recruit_none)
        return
    lines: Dict[str, list] = {}
    for (line, level), caps in ops.items():
        lines.setdefault(line, []).append({"name": level, "capabilities": caps})
    body = {"mod": dest.name, "line": next(iter(lines)), "levels": [],
            "also": [{"line": ln, "levels": lvls} for ln, lvls in lines.items()]}
    bp = bld.plan_edit(dest, body)
    if bp.errors or not bp.edb_text:
        plan.recruit_pools = []
        plan.recruit_none = "; ".join(str(e) for e in bp.errors) or ""
        plan.warnings.append(_i18n.msg("eng.transfer.recruit_refused",
                                       "RECRUITMENT NOT SET: {why}", why=plan.recruit_none or "nothing to write"))
        return
    plan.recruit_text = bp.edb_text
    plan.warnings.append(_i18n.msgN(
        "eng.transfer.recruit_set", len(plan.recruit_pools),
        "RECRUITMENT: {count} recruit pool is added for {unit} ({owners}).",
        "RECRUITMENT: {count} recruit pools are added for {unit} ({owners}).",
        unit=new_type, owners=", ".join(owners)))


def _plan_own_skins(plan: TransferPlan, block: str) -> None:
    """92c: each copied entry keeps texture records for its owners only.

    The owners are the final block's ``ownership`` (and ``slave`` for a rebel
    or mercenary, and ``default`` where an entry has one), so a faction the
    unit arrives for that the source never skinned gets a record cloned from
    the donor, as :func:`modeldb.set_texture_factions` does for the editor's
    faction checklist. The files only the dropped records named are not copied.
    """
    owners = [o.strip().lower() for o in edu_mod._parse_block(block).ownership
              if o.strip() and o.strip().lower() != "all"]
    if not owners:
        return
    if plan.mercenary or "slave" in owners:
        owners.append("slave")
    norm = lambda p: (p or "").replace("\\", "/").lower().lstrip("/").removeprefix("data/")  # noqa: E731
    keep_paths, drop_paths = set(), set()
    out = []
    for final_name, entry in plan.add_entries:
        have = [t.faction for t in entry.main_textures]
        wanted = list(dict.fromkeys(owners + (["default"] if "default" in have else [])))
        raw = modeldb.set_texture_factions(entry.raw, wanted,
                                           prefer=plan.texture_donor or None,
                                           pad=entry.first_entry_pad)
        new = modeldb.parse_entry_text(raw, pad=entry.first_entry_pad)
        new.raw = raw
        kept = {t.faction for t in new.main_textures}
        for t in entry.main_textures + entry.attach_textures:
            paths = {norm(t.texture), norm(t.normal), norm(t.sprite)} - {""}
            (keep_paths if t.faction in kept else drop_paths).update(paths)
            if t.faction not in kept:
                plan.skins_dropped += 1
        out.append((final_name, new))
    plan.add_entries = out
    plan.skins_kept = sorted({f for _n, e in out for f in (t.faction for t in e.main_textures)})
    gone = drop_paths - keep_paths
    # a sprite's sheets travel beside it: france_x_sprite.spr, _000.texture...
    stems = {g[:-4] for g in gone if g.endswith(".spr")}
    kept_assets = []
    for src_abs, rel in plan.asset_files:
        r = norm(rel)
        if r in gone or any(r.startswith(s + "_") for s in stems):
            plan.skins_saved_files += 1
            try:
                plan.skins_saved_bytes += Path(src_abs).stat().st_size
            except OSError:
                pass
            continue
        kept_assets.append((src_abs, rel))
    plan.asset_files = kept_assets
    if plan.skins_dropped:
        plan.warnings.append(_i18n.msg(
            "eng.transfer.own_skins_only",
            "ONLY THE OWNERS' SKINS: {dropped} texture record(s) for factions that will not own the unit were left out ({kept} kept), and {files} file(s), {mb} MB, are not copied.",
            dropped=plan.skins_dropped, kept=", ".join(plan.skins_kept), files=plan.skins_saved_files,
            mb=f"{plan.skins_saved_bytes / 1e6:.1f}"))


def _swap_banners(plan: TransferPlan, block: str) -> str:
    """The unit's ``banner`` lines with :func:`_plan_banners`' swaps applied."""
    for (kind, name), to in plan.banner_swaps.items():
        key = f"banner {kind}"
        for m in list(banners_mod._BAN.finditer(block)):
            if m.group(1).lower() == kind and m.group(2).lower() == name:
                block = edu_mod.set_field(block, key, to) if to else edu_mod.remove_field(block, key)
                break
    return block


def _build_unit_block(plan: TransferPlan, unit) -> str:
    """Compose the EDU block to write: base template + rename/model rewrites + overrides."""
    # A parsed block runs up to the next `type` line in the SOURCE file, so it can
    # drag along blank lines and a decorative section-banner comment that actually
    # introduces the NEXT source unit - meaningless (and confusing) once copied
    # alone into the destination file.
    block = edu_mod.strip_trailing_filler(unit.raw)
    # 1) inherit stats/attrs/ownership/era from the base unit, if any. Replacing
    #    inherits the icon-folder pins too - the block keeps the replaced unit's
    #    identity, so its cards must stay findable where they already are.
    if plan.base_unit is not None:
        block = compose_with_base(
            block, plan.base_unit.raw, plan.base_field_groups,
            copy_keys=edu_mod.REPLACE_COPY_KEYS if plan.replace_type else None)
    # pin the icon folders (base ownership change, or the merc folders) - placed
    # right before recruit_priority_offset, matching where mods conventionally
    # keep these fields, instead of always trailing at the very end of the block.
    # Reversed so each insert lands right before the anchor: dict order is
    # card_pic_dir then info_pic_dir, and inserting info_pic_dir FIRST (right
    # before recruit_priority_offset) then card_pic_dir (also right before it,
    # pushing info_pic_dir down) yields the conventional info/card/recruit order.
    for key, folder in reversed(list(plan.icon_dir_overrides.items())):
        block = edu_mod.set_field_before(block, key, folder,
                                         anchor_keys=("recruit_priority_offset",))
    # 2) apply conflict rename + bmdb model-ref renames
    type_new = plan.resolved_type if plan.resolved_type != plan.unit_type else None
    dict_new = plan.resolved_dict if plan.resolved_dict != unit.dictionary else None
    if type_new or dict_new or plan.model_renames:
        block = edu_mod.rewrite_block(block, type_new=type_new, dict_new=dict_new,
                                      model_map=plan.model_renames)
    # the mount definition was renamed to dodge a clash -> point the EDU at it
    if plan.mount_rename:
        block = edu_mod.set_field(block, "mount", plan.mount_rename[1])
    # a siege engine was renamed to dodge a clash -> point the EDU at the new name
    for field_key, new_name in plan.engine_renames.items():
        block = edu_mod.set_field(block, field_key, new_name)
    # 3) pin accent / voice_type at the block the copied voice entry lives in -
    #    before the manual overrides, so typing your own accent still wins (the
    #    composer locks those two fields, but a saved batch config could carry one)
    if plan.sound_action == "copy":
        block = sounds.set_voice_fields(block, plan.sound_accent, plan.sound_class)
    # 4) manual per-field overrides. `type` and `dictionary` are not editable when
    #    replacing: they ARE the unit being replaced, and rewriting one here would
    #    rename that unit (and orphan its localisation entry and icons) rather
    #    than swap its models. Otherwise a typed one is already in the plan's
    #    resolved names, written above.
    for k, v in plan.options.field_overrides.items():
        if k in ("type", "dictionary"):
            continue
        # A renamed mount has already been written above. Re-applying the typed
        # source name here would undo that collision resolution and leave a
        # dangling mount reference.
        if k == "mount" and plan.mount_rename:
            continue
        # An empty era line is invalid EDU and crashes the game. Clearing an era
        # ownership list means remove its field, whether it came from the source
        # or was inherited from a base, rather than serialising a blank value.
        if k in ("era 1", "era 2") and not v.strip():
            block = edu_mod.remove_field(block, k)
            continue
        block = edu_mod.set_field(block, k, v)
    # 4b) the factions the destination has not got, out of `ownership` and the
    #     `era` lines, whichever of the source, the base or an override put them
    #     there. After the overrides, so a hand-typed faction is held to it too.
    #     The source's own lines are first put through the faction map
    block = _map_block_factions(plan, block)
    block = _drop_unknown_factions(plan, block)
    # 4c) the engine's ceilings: the soldier count held to what the destination
    #     can take, and anything else past one said
    block = _hold_ceilings(plan, block)
    # 4d) 92d: a banner the destination has not got, swapped for one it has
    if plan.banner_swaps:
        block = _swap_banners(plan, block)
    # Do this after field overrides: an edited stat line can be the one that
    # named a colliding projectile, so it too must point at the resolved name.
    if plan.projectile_renames:
        block = edu_mod.rewrite_stat_projectile(block, plan.projectile_renames)
    # 5) mercenary flag last, so a manual `attributes` override can't drop it
    if plan.mercenary:
        block = edu_mod.add_attribute(block, MERC_ATTR)
    return block


_FACTION_LINE = re.compile(r"^(\s*)(ownership|era\s+\d+)(\s+)([^;\r\n]*?)([ \t]*(?:;[^\r\n]*)?)(\r?\n?)$",
                           re.IGNORECASE)


_SOLDIER_LINE = re.compile(r"^([ \t]*soldier[ \t]+[^,\r\n]+,[ \t]*)(\d+)", re.IGNORECASE | re.MULTILINE)


def _dest_men_max(dest) -> int:
    """The most men any of ``dest``'s own units has: proof of what its engine
    takes. ROCSS and Reforged top out at exactly 100, the M2TW guide's limit;
    DaC, whose M2TWEOP lifts it, has twenty units of 120."""
    best = 0
    for u in dest.edu.units:
        m = _SOLDIER_LINE.search(getattr(u, "raw", "") or "")
        if m:
            best = max(best, int(m.group(2)))
    return best


def _hold_ceilings(plan: "TransferPlan", block: str) -> str:
    """Phase 39's ceilings on the block about to be written. The soldier count
    is held to the engine's 100 unless the destination's own units already go
    past it; every other ceiling (attack, hit points, officers...) is said, not
    changed, since the engine takes those and caps them itself."""
    from . import educeil
    plan.soldiers_held = (0, 0)
    m, most = _SOLDIER_LINE.search(block), educeil.limits(plan.dest).men_max
    if m and int(m.group(2)) > most:
        try:
            ok = _dest_men_max(plan.dest)
        except Exception:
            ok = 0
        if ok <= most:
            plan.soldiers_held = (int(m.group(2)), most)
            block = block[:m.start(2)] + str(most) + block[m.end(2):]
    plan.ceilings = [f["message"] for f in educeil.unit_findings(block, limits=educeil.limits(plan.dest))
                     if f.get("field") != "soldier" or not plan.soldiers_held[0]]
    return block


#: skin record names that are not factions: kept as they are
_SKIN_TOKENS = {"merc", "default"}


def _plan_faction_map(plan: "TransferPlan", source: Mod, dest: Mod, unit) -> None:
    """Which destination faction each of the unit's source factions lands as.

    The source's factions are its ``ownership`` and every faction its models
    carry a skin for. Each is proposed as: the user's pick
    (``options.faction_map``), else the destination faction with the same code,
    else the one with the same in-game name (``jerusalem`` and ``orderjeru``),
    else none, left out. A code match whose two in-game names differ (base
    ``england`` is England, DaC's is Mordor) is flagged, as are two factions
    landing on one and a faction left out, so nothing is matched by code alone
    without the prompt saying so. A destination whose factions cannot be read
    is not mapped.
    """
    try:
        dest_facs = [f.lower() for f in dest.faction_cultures]
        cultures = {c.lower() for c in source.faction_cultures.values() if c}
    except Exception:
        return
    if not dest_facs:
        return
    sn, dn = source.faction_names, dest.faction_names
    norm = lambda s: re.sub(r"\s+", " ", (s or "").strip().lower())  # noqa: E731
    by_name: Dict[str, str] = {}
    for f in dest_facs:
        if norm(dn.get(f)):
            by_name.setdefault(norm(dn.get(f)), f)
    facs = [f.lower() for f in unit.ownership]
    for m in unit.model_names():
        e = source.modeldb.get(m)
        if e:
            facs += [t.faction.lower() for t in e.main_textures]
    facs = [f for f in dict.fromkeys(facs)
            if f and f != "all" and f not in _SKIN_TOKENS and f not in cultures]
    asked = {k.lower(): (v or "").strip().lower() for k, v in plan.options.faction_map.items()}
    rows = []
    for f in facs:
        s_name = sn.get(f, "")
        if f in asked and (not asked[f] or asked[f] in dest_facs):
            to, how = asked[f], "picked"
        elif f in dest_facs:
            to, how = f, "code"
        elif norm(s_name) in by_name:
            to, how = by_name[norm(s_name)], "name"
        else:
            to, how = "", "none"
        d_name = dn.get(to, "") if to else ""
        flags = []
        if not to:
            flags.append("dropped" if how == "picked" else "missing")
        elif how == "code" and s_name and d_name and norm(s_name) != norm(d_name):
            flags.append("name_differs")
        rows.append({"src": f, "src_name": s_name, "dest": to, "dest_name": d_name,
                     "how": how, "flags": flags})
    landed: Dict[str, int] = {}
    for r in rows:
        if r["dest"]:
            landed[r["dest"]] = landed.get(r["dest"], 0) + 1
    for r in rows:
        if r["dest"] and landed[r["dest"]] > 1:
            r["flags"].append("shared")
    plan.faction_rows = rows
    plan.faction_map = {r["src"]: r["dest"] for r in rows}
    plan.faction_source = {}
    for r in rows:
        if r["dest"]:
            plan.faction_source.setdefault(r["dest"], r["src"])
    unsure = [r["src"] for r in rows if r["flags"] and r["how"] != "picked"]
    if unsure:
        plan.warnings.append(_i18n.msg(
            "eng.transfer.factions_check_map",
            "FACTIONS: check where {factions} land in the destination; the same code can be another faction there, and a faction it has not got is left out.",
            factions=", ".join(unsure)))


def _mount_owner_skins(plan: "TransferPlan", source: Mod, unit, entry):
    """``entry``, the unit's mount, with a skin for every faction that rides it.

    S.S.H.I.M.'s Dievas Guard are Lithuania's alone and ride a horse with skins
    for nineteen factions, Lithuania not one of them: they showed on England's,
    the first listed, and nothing said so. The game has no skin to fall back on
    there. An owner with none takes, in this order, the one picked
    (``options.mount_skins``), its own skin off another mount drawn on the same
    sheets (one that wears the same texture as this for some faction), the
    mercenaries', the first that is not the rebels'.

    The owners of every unit on this mount are given one, not this unit's only,
    so that the next unit to come across finds the same entry and reuses it.
    This unit's are the rows of ``plan.mount_skin_rows``.
    """
    mine = {t.faction.lower(): t for t in entry.main_textures}
    if not mine or "default" in mine:
        return entry
    cultures = {c.lower() for c in source.faction_cultures.values() if c}
    models = {m.type.lower(): [e.lower() for e in m.entries()] for m in source.mount_file.mounts}

    def lacking(u) -> List[str]:
        # a mercenary_unit wears `merc` whoever owns it
        if "mercenary_unit" in [a.lower() for a in u.attributes]:
            return [] if "merc" in mine else ["merc"]
        return [o for o in dict.fromkeys(x.lower() for x in u.ownership)
                if o not in mine and o not in cultures and o != "all"]

    here = [o for o in lacking(unit) if plan.faction_map.get(o, o)]
    riders = [u for u in source.edu.units
              if entry.name.lower() in models.get((u.mount or "").lower(), ())]
    owners = list(dict.fromkeys(here + sorted({o for u in riders for o in lacking(u)})))
    if not owners:
        return entry
    path = lambda t: modeldb.path_key(t.texture)  # noqa: E731
    kin = []
    for nm in dict.fromkeys(e for names in models.values() for e in names):
        e = source.modeldb.get(nm)
        if (e is not None and nm != entry.name.lower()
                and bool(e.attach_textures) == bool(entry.attach_textures)
                and any(t.faction.lower() in mine and path(mine[t.faction.lower()]) == path(t)
                        for t in e.main_textures)):
            kin.append(e)
    raw = entry.raw
    for owner in sorted(owners):
        found, seen = {}, set()
        for e, facs in [(k, {owner}) for k in kin] + [(entry, set(mine))]:
            for t in e.main_textures:
                if t.faction.lower() in facs and path(t) not in seen:
                    seen.add(path(t))
                    found[f"{e.name.lower()}|{t.faction.lower()}"] = (e, t)
        merc = [k for k, (_e, t) in found.items() if "merc" in mine and path(t) == path(mine["merc"])]
        key = plan.options.mount_skins.get(owner, "")
        if key not in found:
            key = ([k for k in found if k.endswith(f"|{owner}")] or merc
                   or [k for k in found if not k.endswith("|slave")] or list(found))[0]
        e, t = found[key]
        raw = modeldb.add_texture_record(
            raw, owner, t, next((a for a in e.attach_textures if a.faction == t.faction), None),
            pad=entry.first_entry_pad)
        if owner in here:
            plan.mount_skin_rows.append({
                "owner": owner, "entry": entry.name, "skin": key, "reused": False,
                "choices": [{"key": k, "entry": c.name, "faction": x.faction, "texture": x.texture}
                            for k, (c, x) in found.items()]})
    new = modeldb.parse_entry_text(raw, pad=entry.first_entry_pad)
    new.raw = raw
    new.first_entry_pad = entry.first_entry_pad
    return new


def _mount_skin_reused(plan: "TransferPlan", have) -> None:
    """The destination has this very mount and keeps it: the rows left are the
    owners it has no skin for, with nothing to choose."""
    there = {t.faction.lower() for t in have.main_textures}
    plan.mount_skin_rows = [dict(r, reused=True, skin="", choices=[]) for r in plan.mount_skin_rows
                            if plan.faction_map.get(r["owner"], r["owner"]) not in there]


def _mount_skin_warnings(plan: "TransferPlan") -> None:
    given: Dict[str, List[str]] = {}
    for r in plan.mount_skin_rows:
        given.setdefault(r["skin"], []).append(r["owner"])
    for skin, owners in given.items():
        mount = plan.mount_skin_rows[0]["entry"]
        if not skin:
            plan.warnings.append(_i18n.msg(
                "eng.transfer.mount_skin_reused",
                "MOUNT SKIN: the destination's '{mount}' has no skin for {owners} and is left as it is. Add one in the BMDB Editor.",
                mount=mount, owners=", ".join(owners)))
            continue
        entry, fac = skin.rsplit("|", 1)
        plan.warnings.append(_i18n.msg(
            "eng.transfer.mount_skin_given",
            "MOUNT SKIN: '{mount}' has no skin for {owners}. The {faction} skin of '{entry}' is used.",
            mount=mount, owners=", ".join(owners), faction=fac, entry=entry))


def _map_block_factions(plan: "TransferPlan", block: str) -> str:
    """``block``'s ``ownership`` and ``era N`` lines put through the faction
    map, when they are the source's own: a base unit's or a typed override's
    already name the destination's factions."""
    if not plan.faction_map or plan.base_unit is not None:
        return block
    typed = {re.sub(r"\s+", " ", k.lower()) for k in plan.options.field_overrides}
    out = []
    for line in block.splitlines(keepends=True):
        m = _FACTION_LINE.match(line)
        key = re.sub(r"\s+", " ", m.group(2).lower()) if m else ""
        if not m or key in typed:
            out.append(line)
            continue
        vals = [v.strip() for v in m.group(4).split(",") if v.strip()]
        keep = list(dict.fromkeys(plan.faction_map.get(v.lower(), v) for v in vals))
        keep = [v for v in keep if v]
        if keep == vals:
            out.append(line)
            continue
        if not keep:
            if key != "ownership":
                continue
            keep = ["slave"]
        out.append(f"{m.group(1)}{m.group(2)}{m.group(3)}{', '.join(keep)}{m.group(5)}{m.group(6)}")
    return "".join(out)


def _map_skins(plan: "TransferPlan") -> None:
    """The copied entries' skin records renamed to the destination factions
    they land as, and the ones left out dropped (:func:`_plan_faction_map`)."""
    if not plan.faction_map:
        return
    out, left = [], set()
    for final_name, entry in plan.add_entries:
        raw = modeldb.map_texture_factions(entry.raw, plan.faction_map, pad=entry.first_entry_pad)
        if raw != entry.raw:
            new = modeldb.parse_entry_text(raw, pad=entry.first_entry_pad)
            new.raw = raw
            new.first_entry_pad = entry.first_entry_pad
            left |= set(entry.texture_files()) - set(new.texture_files())
            entry = new
        out.append((final_name, entry))
    plan.add_entries = out
    if plan.dest.game == "rome":        # a sheet nobody there wears stays behind
        worn = {f for _n, e in out for f in e.texture_files()}
        gone = {plan.path_map.get(f, f) for f in left - worn}
        stems = tuple(f[:-len(".spr")] + "_" for f in gone if f.endswith(".spr"))
        plan.asset_files = [(a, rel) for a, rel in plan.asset_files if rel not in gone and not (stems and rel.startswith(stems))]
    if plan.texture_donor:
        plan.texture_donor = plan.faction_map.get(plan.texture_donor, plan.texture_donor)


def _drop_unknown_factions(plan: "TransferPlan", block: str) -> str:
    """``block`` with every faction its ``ownership`` and ``era N`` lines name
    that the destination's descr_sm_factions.txt has not got left out
    (``all`` is a keyword, kept). An ``era`` line left empty goes; an empty
    ``ownership`` becomes ``slave``, and the plan says so. What was dropped is
    on ``plan.factions_dropped``. A destination whose factions cannot be read
    is not checked."""
    try:
        fc = plan.dest.faction_cultures
        # a culture is an owner too: the stock siege units say
        # `ownership northern_european, ...`
        valid = {f.lower() for f in fc} | {c.lower() for c in fc.values() if c}
    except Exception:
        valid = set()
    plan.factions_dropped = {}
    plan.factions_left_only_slave = False
    if not valid:
        return block
    valid.add("all")
    out = []
    for line in block.splitlines(keepends=True):
        m = _FACTION_LINE.match(line)
        if not m:
            out.append(line)
            continue
        key = re.sub(r"\s+", " ", m.group(2).lower())
        vals = [v.strip() for v in m.group(4).split(",") if v.strip()]
        gone = [v for v in vals if v.lower() not in valid]
        if not gone:
            out.append(line)
            continue
        plan.factions_dropped[key] = gone
        keep = [v for v in vals if v.lower() in valid]
        if not keep:
            if key != "ownership":
                continue                      # an era no destination faction is in
            keep = ["slave"]
            plan.factions_left_only_slave = True
        out.append(f"{m.group(1)}{m.group(2)}{m.group(3)}{', '.join(keep)}{m.group(5)}{m.group(6)}")
    return "".join(out)


def apply_transfer(plan: TransferPlan) -> Dict:
    """Apply the plan in-place into the destination mod, with backups + a log record."""
    if plan.errors:
        raise ValueError(_i18n.msg("eng.transfer.cannot_apply", "cannot apply: {why}", why="; ".join(plan.errors)))
    if plan.base_error:
        raise ValueError(_i18n.msg("eng.transfer.cannot_apply", "cannot apply: {why}", why=plan.base_error))
    if plan.option_error:
        raise ValueError(_i18n.msg("eng.transfer.cannot_apply", "cannot apply: {why}", why=plan.option_error))
    if plan.skipped:
        log.info("APPLY  %r skipped - it already exists in %s and the conflict "
                 "option is 'skip'; nothing was written", plan.unit_type, plan.dest.name)
        rec = _base_record(plan, applied=False, note="skipped (unit exists, conflict=skip)")
        config.append_log(rec)
        return rec

    tid = config.new_transfer_id()
    backup_root = config.backup_root_for(tid)
    manifest = {"backed_up": [], "created": []}
    # A write that fails halfway used to leave the files before it written: the
    # EDU block with no text, models or assets behind it, which the game then
    # crashes on. Everything written so far is put back from the backups the
    # writes already took, and the error says so.
    try:
        return _apply_writes(plan, tid, backup_root, manifest)
    except Exception as e:
        log.error("APPLY  id=%s failed, putting back what it wrote: %s", tid, e)
        try:
            _put_back(plan.dest.data, backup_root, manifest)
            from . import changesets
            changesets.undone({"dest_root": str(plan.dest.root), "manifest": manifest})
        except Exception as e2:                          # noqa: BLE001
            log.error("APPLY  id=%s could not put everything back: %s (backups in %s)",
                      tid, e2, backup_root)
            raise RuntimeError(_i18n.msg(
                "eng.transfer.failed_rollback_failed",
                "the transfer failed ({e}) and putting the files back failed too ({e2}); the backups are in {path}",
                e=e, e2=e2, path=backup_root)) from e
        finally:
            _invalidate(plan.dest)
        raise RuntimeError(_i18n.msg(
            "eng.transfer.failed_rolled_back",
            "the transfer failed, and every file it had written was put back as it was: {e}",
            e=e)) from e


def _apply_writes(plan: TransferPlan, tid: str, backup_root: Path, manifest: Dict) -> Dict:
    """:func:`apply_transfer`'s writes, each recorded in ``manifest`` as it goes."""
    dest = plan.dest
    source = plan.source
    unit = plan.picked or plan.plain_unit or source.edu.by_type()[plan.unit_type]

    # Both mods, as they are on disk *before* anything is written. When a transfer
    # produces a broken destination the first question is which files these were.
    fingerprint(source)
    fingerprint(dest)
    log.info("APPLY  id=%s  %r  %s -> %s", tid, plan.unit_type, source.name, dest.name)
    log.info("  backups -> %s", backup_root)
    _log_plan(plan)

    # ---- 0) Phase 83: the animations, into the packs, before anything else,
    # so a refusal (the game running, no room, the packs changed) writes
    # nothing at all. Planned again against the packs as they are now: a unit
    # before this one in a batch may have brought the same skeleton, which is
    # then reused, and the names the entries were given must still be right.
    if plan.anim_port is not None:
        fresh = animpack.plan_port(plan.source.data, dest.data,
                                   [s.name for s in plan.anim_port.skeletons], tag=plan.anim_port.tag)
        if not fresh.ok:
            raise ValueError(_i18n.msg("eng.transfer.cannot_bring_the_animations", "cannot bring the animations: {why}",
                                       why="; ".join(fresh.errors)))
        if fresh.renames != plan.anim_port.renames:
            raise ValueError(_i18n.msg("eng.transfer.the_destinations_skeleton_pack_changed_since", "the destination's skeleton pack changed since this transfer was planned, and the skeletons would land under other names; plan it again"))
        port_manifest = animpack.apply_port(fresh, backup_root)
        manifest["backed_up"].extend(port_manifest["backed_up"])
        manifest["appended"] = port_manifest["appended"]
        for r in port_manifest["appended"]:
            file_op("APPEND", dest.data / r["rel"], f"+{r['added']} bytes (animations brought)")
        plan.anim_port = fresh

    def backup_and(rel: str) -> Path:
        """Ensure a backup of dest/data/<rel> exists (if the file exists) and return the target path."""
        target = dest.data / rel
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

    def write_text(rel: str, text: str, encoding: str, exact: bool = False):
        """Write one of the destination's text files.

        ``exact`` writes the string's line endings through untouched, for the
        parsers that now READ them untouched (projectiles, mounts, engines).
        Everything else still lets the platform put the CR back, because its
        serialiser emits bare LF and always has. Handing exact text to the
        translating writer would turn every CRLF into CRCRLF.
        """
        target = backup_and(rel)
        target.parent.mkdir(parents=True, exist_ok=True)
        if exact:
            kb.write_text(target, text, encoding)
        else:
            target.write_text(text, encoding=encoding)
        file_op("WRITE", target, f"{encoding}, {len(text)} chars")

    # ---- 0b) Phase 84: what a pack rebuild reads for the skeletons just
    # brought - loose .cas files, .evt files and descr_skeleton.txt blocks -
    # built from the packs as they now are. Each file is new (a file already at
    # a path is left alone), so Undo deletes it; the text is backed up whole.
    if plan.anim_port is not None and plan.options.keep_rebuildable:
        added = [(s.dest_name, s.name) for s in plan.anim_port.skeletons if s.appends]
        if added:
            loose = animloose.build(dest.data, added, source.data, plan.anim_port.tag)
            for f in loose.files:
                target = backup_and(f.rel)
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(f.data)
                file_op("WRITE", target, f"{f.size} bytes ({f.kind}, kept rebuildable)")
            if loose.blocks:
                old = kb.read_text(dest.data / loose.text_rel, "latin-1")
                write_text(loose.text_rel, animloose.append_blocks(
                    old, loose.blocks, f"brought from {source.name} by Unit Transfer ({tid})"),
                    "latin-1", exact=True)
            plan.anim_loose = loose

    conflicts = {c.rel: c for c in plan.asset_conflicts}
    coming = [rel for _src, rel in plan.asset_files]
    # Relocating modes write into a folder of our own, so replacing anything that
    # happens to sit there is the right call.
    asset_mode = ("overwrite"
                  if plan.options.asset_conflict in ("overwrite", "reroute", "mod_folder")
                  else "use_existing")
    icon_mode = "overwrite" if plan.options.icon_conflict == "overwrite" else "use_existing"
    # Engine files sit outside unit_models/ and are never relocated (their textures
    # are baked into the mesh binaries), so a relocating asset mode must NOT drag
    # them along into overwriting the destination's shared siege-engine files.
    engine_mode = ("overwrite" if plan.options.engine_conflict == "overwrite"
                   else "use_existing")

    def copy_asset(src_abs: Path, rel: str, mode: str):
        target = dest.data / rel
        if target.exists():
            c = conflicts.get(rel)
            identical = c.identical if c is not None else (
                target.stat().st_size == src_abs.stat().st_size
                and filecmp.cmp(src_abs, target, shallow=False))
            if identical:
                file_op("SAME", target, "byte-identical in both mods - not copied")
                return                       # byte-identical -> reuse existing
            if mode != "overwrite":
                # differing file, user chose to keep the destination's version
                manifest.setdefault("kept_existing", []).append(rel)
                file_op("KEEP", target, f"differs from the source's copy, mode={mode}")
                return
            backup_and(rel)                  # overwriting a differing file: back up first
        else:
            manifest["created"].append(rel)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src_abs, target)
        file_op("COPY", target, f"from {src_abs}")

    # ---- 1) EDU (and/or the M2TWEOP unit files) ----
    # `models` mode writes no unit: not the EDU block, not an M2TWEOP file, and
    # not the localisation record below. Everything else in this function is
    # already inert for it - the planner resolved no mount, projectile, engine,
    # voice or icon - so the modeldb write and the asset copy are all that run.
    edu_text, eop_texts, eop_removes = ("", {}, []) if plan.models_mode         else _compose_edu(plan, unit)
    if edu_text:
        write_text("export_descr_unit.txt", edu_text, edu_mod.ENCODING)
    if eop_texts or eop_removes:
        eop.write_split(dest, eop_texts, eop_removes, backup_root, manifest)

    # ---- 2) localisation ----
    # A replaced unit keeps its own name and description: the entry belongs to the
    # destination unit, which still exists and is still called what it was called.
    # Overwriting it would rename a unit the player already knows, which is not
    # what "swap this unit's models" asks for.
    loc_entry = (None if (plan.replace_type or plan.models_mode)
                 else source.loc.get(unit.dictionary))
    if loc_entry is not None:
        loc_text, loc_read_as = localization.read_for_edit(dest.export_units_path, dest)
        # `new_name` is what the player will see. Without it the record is a copy
        # of the source's, which is right when the same unit crosses mods and
        # wrong when the point was to make a unit of your own out of one.
        shown = plan.resolved_name or loc_entry.name or ""
        loc_text = localization.upsert_record(
            loc_text, plan.resolved_dict,
            shown, loc_entry.descr or "", loc_entry.descr_short or "")
        loc_encoding = localization.save_encoding(loc_text, loc_read_as)
        note = localization.encoding_warning(dest.export_units_path,
                                             loc_read_as, loc_encoding)
        if note:
            plan.warnings.append(note)
        write_text("text/export_units.txt", loc_text, loc_encoding)
        enums = rome.enums_with(dest, plan.resolved_dict) if dest.game == "rome" else ""
        if enums:
            write_text(rome.ENUMS, enums, "latin-1", exact=True)
    elif not (plan.replace_type or plan.models_mode):
        plan.warnings.append(_i18n.msg("eng.transfer.source_localisation_missing_none_written", "source localisation missing; none written"))

    # ---- 3) modeldb ----
    # 96e5: a replace that reuses entries the destination already has (a swap
    # inside one mod, or an identical model) still owes the replaced unit's
    # owners a skin each, on those entries rather than on copies
    patched: Dict[int, str] = {}
    if plan.replace_type and plan.texture_factions and not getattr(dest, "text_models", False):
        db = dest.modeldb
        reused = {a.final_name.lower() for a in plan.model_actions if a.action == "reuse_identical"}
        for i, e in enumerate(db.entries):
            if e.name.lower() in reused:
                raw = modeldb.add_texture_factions(e.raw, plan.texture_factions,
                                                   prefer=plan.texture_donor or None,
                                                   pad=e.first_entry_pad)
                if raw != e.raw:
                    patched[i] = raw
        if patched:
            plan.warnings.append(_i18n.msg(
                "eng.transfer.skins_on_reused",
                "{n} model(s) it already had were given skins for {factions}, so every owner of '{type}' sees it",
                n=len(patched), factions=", ".join(plan.texture_factions), type=plan.replace_type))
    for i, e in enumerate(dest.modeldb.entries) if plan.give_skins else ():
        if e.name.lower() in plan.give_skins:
            patched[i] = modeldb.add_texture_factions(patched.get(i, e.raw), plan.give_skins[e.name.lower()], pad=e.first_entry_pad)
    if patched and not plan.add_entries:
        db = dest.modeldb
        olds = {i: db.entries[i].raw for i in patched}
        try:
            for i, raw in patched.items():
                db.entries[i].raw = raw
            text = db.to_text()
        finally:
            for i, raw in olds.items():
                db.entries[i].raw = raw      # keep the cached db pristine
        from . import modeltext
        write_text(*modeltext.redirect(dest, "unit_models/battle_models.modeldb", text, modeldb.ENCODING))
    if plan.add_entries:
        db = dest.modeldb
        base = len(db.entries)
        olds = {i: db.entries[i].raw for i in patched}
        for i, raw in patched.items():
            db.entries[i].raw = raw
        appended = []
        nl = "\r\n" if "\r\n" in "".join(e.raw for e in db.entries[:50]) else "\n"
        for final_name, entry in plan.add_entries:
            raw = (modeldb.rename_entry_raw(entry.raw, final_name)
                   if final_name != entry.name else entry.raw)
            # point the entry at the relocated files (re-emits correct length
            # prefixes); a no-op when nothing was rerouted
            raw = modeldb.rewrite_entry_paths(raw, {**plan.path_map, **plan.sprite_renames},
                                              pad=entry.first_entry_pad)
            # give every faction the unit now belongs to a texture record
            if plan.texture_factions:
                raw = modeldb.add_texture_factions(
                    raw, plan.texture_factions, prefer=plan.texture_donor or None,
                    pad=entry.first_entry_pad)
            # the base game's entries are all on one line; lay it out as the
            # destination's own are
            raw = modeldb.standard_layout(raw, nl, pad=entry.first_entry_pad)
            new_entry = modeldb.ModelEntry(
                name=final_name, scale=entry.scale, lods=entry.lods,
                main_textures=entry.main_textures, attach_textures=entry.attach_textures,
                animations=entry.animations, torch_index=entry.torch_index,
                torch=entry.torch, raw=raw)
            new_entry.first_entry_pad = entry.first_entry_pad
            appended.append(new_entry)
        if getattr(dest, "text_models", False):
            # 92a: an M2EX mod that reads descr_model_battle.txt. The entries
            # were renamed, relocated and given their factions' textures in
            # .modeldb form above; each is read back and written as text.
            from . import modeltext
            rel = modeltext.TEXT_REL
            ttext = modeltext.text_from_modeldb(dest, db.to_text()) if patched else \
                kb.read_text(dest.game_or(dest.data / rel), modeltext.ENCODING)
            read = [modeldb.parse_entry_text(e.raw, pad=e.first_entry_pad) for e in appended]
            if dest.game == "rome":
                block = edu_mod.parse_text(edu_text).by_type().get(plan.resolved_type) if edu_text else None
                read = [rome.skins_for(dest, e, dest.owners_of(block.ownership) if block else ()) for e in read]
                own = [getattr(source.modeldb.get(e.name), "text", "") for _n, e in plan.add_entries]
                ttext = modeltext.rome_append(ttext, list(zip(own, read)), dest, coming)
            else:
                ttext = modeltext.append(ttext, read)
            write_text(rel, ttext, modeltext.ENCODING, exact=True)
        else:
            db.entries.extend(appended)
            text = db.to_text()
            del db.entries[base:]          # keep cached db pristine
            write_text("unit_models/battle_models.modeldb", text, modeldb.ENCODING)
        for i, raw in olds.items():
            db.entries[i].raw = raw

    # ---- 3b) mount definition (descr_mount.txt) ----
    if plan.mount_raw:
        mtext = dest.mount_file.to_text()
        if mtext.strip():
            mtext = mtext.rstrip("\r\n") + "\n\n" + plan.mount_raw
        else:                       # destination had no descr_mount.txt at all
            mtext = plan.mount_raw
        nl = kb.newline_of(mtext)
        mtext = kb.to_newline(mtext, nl)
        if not mtext.endswith(nl):
            mtext += nl
        write_text("descr_mount.txt", mtext, mounts.ENCODING, exact=True)

    # ---- 3c) projectile definitions (descr_projectile.txt) ----
    if plan.projectile_raws:
        ptext = dest.projectile_file.to_text()
        # The block comes out of the SOURCE mod and need not be written the way
        # this file is written, so it is rewritten to the destination's ending
        # rather than dropped into the middle of it as it stands.
        nl = kb.newline_of(ptext)
        block = (nl + nl).join(r.strip("\r\n") for r in plan.projectile_raws)
        if dest.game == "rome":
            block = rome.repath(block, dest, coming)
        if ptext.strip():
            ptext = ptext.rstrip("\r\n") + nl + nl + block
        else:                       # destination had no descr_projectile.txt at all
            ptext = block
        ptext = kb.to_newline(ptext, nl)
        if not ptext.endswith(nl):
            ptext += nl
        write_text(dest.descr_projectile_path.name, ptext, projectiles_mod.ENCODING, exact=True)

    # ---- 3c1) area effects the projectiles name (descr_area_effects.xml) ----
    # 2026-12-14: each block goes in before the list's closing tag, written
    # with the file's own line ending
    if plan.area_effect_chunks:
        from . import areaeffects
        current = dest.data / areaeffects.REL
        atext = (kb.read_text(current, areaeffects.lx.ENCODING) if current.exists()
                 else kb.read_text(Path(plan.area_effect_seed), areaeffects.lx.ENCODING))
        nl = kb.newline_of(atext)
        blk = kb.to_newline("".join(c if c.endswith(("\n", "\r")) else c + nl
                                    for c in plan.area_effect_chunks), nl)
        at = atext.lower().rfind("</" + areaeffects.LIST_TAG + ">")
        if at < 0:
            raise RuntimeError(_i18n.msg("eng.transfer.area_effects_no_list",
                                         "descr_area_effects.xml has no </area_effects> to add to"))
        line0 = atext.rfind("\n", 0, at) + 1
        cut = line0 if not atext[line0:at].strip() else at
        atext = atext[:cut] + blk + atext[cut:]
        write_text(areaeffects.REL, atext, areaeffects.lx.ENCODING, exact=True)

    # ---- 3c2) effect sets the projectiles reference (M2EX destinations) ----
    # Appended to the destination's own file of the same name, because which of
    # the effect files a set lives in is what the set MEANS to the engine (see
    # unittransfer.effects). Grouped so a file is read, appended to and written
    # once however many blocks landed in it.
    if plan.effect_blocks:
        by_file = {}
        for rel, raw in plan.effect_blocks:
            by_file.setdefault(rel, []).append(raw)
        for rel, raws in by_file.items():
            current = dest.data / rel
            seed = plan.effect_seeds.get(rel)
            etext = (kb.read_text(current, effects_mod.ENCODING) if current.exists()
                     else kb.read_text(Path(seed), effects_mod.ENCODING) if seed else "")
            nl = kb.newline_of(etext)     # same rule as the projectiles above
            blk = (nl + nl).join(r.strip("\r\n") for r in raws)
            etext = (etext.rstrip("\r\n") + nl + nl + blk) if etext.strip() else blk
            etext = kb.to_newline(etext, nl)
            if not etext.endswith(nl):
                etext += nl
            write_text(rel, etext, effects_mod.ENCODING, exact=True)

    # the effect files the manifest did not load yet, added to it
    if plan.effect_manifest_adds:
        man = dest.data / effects_mod.MANIFEST
        seed = plan.effect_seeds.get(effects_mod.MANIFEST)
        mtext = (kb.read_text(man, effects_mod.ENCODING) if man.exists()
                 else kb.read_text(Path(seed), effects_mod.ENCODING) if seed else "")
        nl = kb.newline_of(mtext)
        mtext = mtext.rstrip("\r\n") + nl + nl.join(plan.effect_manifest_adds) + nl
        write_text(effects_mod.MANIFEST, mtext, effects_mod.ENCODING, exact=True)

    # ---- 3c4) 92b: the recruit pools, through the Recruitment tab's writer ----
    if plan.recruit_text:
        from . import buildings as bld
        write_text(bld.EDB_REL, plan.recruit_text, bld.ENCODING, exact=True)

    # ---- 3c3) 92d: the banners the unit carries, ported ----
    if plan.banner_text:
        write_text(banners_mod.REL, plan.banner_text, banners_mod.ENCODING, exact=True)

    # ---- 3d) siege engines ----
    for rel, raws, current in (
            ("descr_engines.txt", plan.engine_raws,
             lambda: dest.engine_file.to_text()),
            ("descr_mounted_engines.txt", plan.mounted_engine_raws,
             lambda: dest.mounted_engine_file.to_text()),
            ("descr_engine_skeleton.txt", plan.engine_skeleton_raws,
             lambda: dest.engine_skeleton_file.to_text())):
        if not raws:
            continue
        text = current()
        nl = kb.newline_of(text)          # same rule as the projectiles above
        block = (nl + nl).join(r.strip("\r\n") for r in raws)
        if dest.game == "rome":
            block = rome.repath(block, dest, coming)
        text = (text.rstrip("\r\n") + nl + nl + block) if text.strip() else block
        text = kb.to_newline(text, nl)
        if not text.endswith(nl):
            text += nl
        write_text(rel, text, engines_mod.ENCODING, exact=True)

    # ---- 3e) voice bank ----
    if plan.sound_text:
        write_text(sounds.EDS_REL, plan.sound_text, sounds.ENCODING)
    if plan.weapon_sounds:
        # off the file as it is now: a batch adds one unit after another
        text = weaponsounds.read(dest)
        for like, qualifier in plan.weapon_sounds:
            text = weaponsounds.add(text, plan.resolved_type, like, qualifier)
        write_text(weaponsounds.REL, text, weaponsounds.ss.ENCODING, exact=True)
    for rel, raw in plan.sound_files:
        target = backup_and(rel)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(raw)
        file_op("WRITE", target, f"{len(raw)} bytes")
    for rel in plan.sound_compiled:
        target = backup_and(rel)
        if target.exists():
            os.remove(target)
            file_op("DELETE", target, "the game builds it again from the sound texts")

    # ---- 4) assets + icons ----
    engine_rels = {r.lower() for r in plan.engine_assets}
    for src_abs, rel in plan.asset_files:
        copy_asset(src_abs, rel,
                   engine_mode if rel.lower() in engine_rels else asset_mode)
    for src_abs, rel in plan.icon_files:
        copy_asset(src_abs, rel, icon_mode)

    rec = _base_record(plan, applied=True, transfer_id=tid)
    rec["manifest"] = manifest
    rec["backup_root"] = str(backup_root)
    config.append_log(rec)

    counted(manifest, [f"{len(plan.add_entries)} battle-model entr"
                       + ("y" if len(plan.add_entries) == 1 else "ies")
                       + " added; no unit written"
                       + (f"; mount {plan.mount_name!r} ({plan.mount_action})"
                          if plan.mount_only else "")] if plan.models_mode else
                      [f"written as {plan.resolved_type!r}"
                       + (f" into the M2TWEOP file {plan.eop_file}" if plan.eop_file
                          else " in export_descr_unit.txt")])
    log.info("APPLY  done id=%s", tid)

    # invalidate dest caches so a subsequent plan sees the new state
    _invalidate(dest)
    return rec


def _log_plan(plan: TransferPlan) -> None:
    """Everything the planner decided, before any of it is written.

    The human summary in :meth:`TransferPlan.summary` is what the UI shows and it
    is already logged; this is the part that summary deliberately leaves out -
    every model, every renamed name, every file, every path rewrite. It only
    exists to be read after the fact, so it goes to the file at DEBUG and the
    console never sees it.
    """
    opts = plan.options
    block("  options:", [
        f"mode             {opts.mode}"
        + (f"   [replacing {plan.replace_type!r}]" if plan.replace_type else ""),
        f"base unit        {opts.base_type or '(none)'}",
        f"on_conflict      {opts.on_conflict}"
        + ("   (the destination already has this type)" if plan.unit_conflict else ""),
        f"asset_conflict   {opts.asset_conflict}",
        f"icon_conflict    {opts.icon_conflict}",
        f"engine_conflict  {opts.engine_conflict}",
        f"eop_target       {opts.eop_target}"
        + (f"   -> {plan.eop_file}" if plan.eop_file else "   -> export_descr_unit.txt"),
        f"reroute dir      {plan.reroute_dir or '(assets stay where they are)'}",
        "field groups     " + ", ".join(
            f"{g}={getattr(opts, g)}" for g in
            ("soldier_from", "officer_from", "mount_from", "crew_from", "upgrade_from")),
        "include          " + ", ".join(
            g for g in ("include_officers", "include_mount", "include_crew",
                        "include_projectile", "include_engine")
            if getattr(opts, g)),
        f"taken from base  {', '.join(plan.base_field_groups) or '(none)'}",
        f"mercenary        attribute={plan.mercenary}, icons={plan.merc_icons}",
        f"sound            mode={opts.sound_mode}, donor={opts.sound_donor or '(none)'}"
        f" -> action={plan.sound_action or '(none)'}",
        f"field overrides  {', '.join(sorted(opts.field_overrides)) or '(none)'}",
        f"excluded models  {', '.join(opts.exclude_models) or '(none)'}",
    ], level=logging.DEBUG)

    block("  battle model entries:",
          [f"{a.source_name} -> {a.final_name}  [{a.action}]"
           + (f"  - {a.reason}" if a.reason else "")
           for a in plan.model_actions] or ["(none)"], level=logging.DEBUG)
    if plan.path_map or plan.sprite_renames:
        block("  asset paths rewritten in the copied bmdb entries:",
              [f"{old} -> {new}" for old, new in
               sorted({**plan.path_map, **plan.sprite_renames}.items())],
              level=logging.DEBUG)
    block(f"  asset files to copy ({len(plan.asset_files)}):",
          [rel for _src, rel in plan.asset_files] or ["(none)"], level=logging.DEBUG)
    block(f"  icon files to copy ({len(plan.icon_files)}):",
          [rel for _src, rel in plan.icon_files] or ["(none)"], level=logging.DEBUG)
    if plan.asset_conflicts:
        block(f"  files that already exist in the destination ({len(plan.asset_conflicts)}):",
              [f"{c.rel}  [{c.kind}]  "
               + ("identical" if c.identical
                  else f"DIFFERENT - source {c.src_size} B, destination {c.dst_size} B")
               for c in plan.asset_conflicts], level=logging.DEBUG)
    # name the model behind each missing skeleton: "EUR_Troll_Mace_XL" alone doesn't
    # say whether the soldier line, an officer or the mount dragged it in.
    soldier_skels = set(plan.soldier_skeletons_missing())
    for label, names in (("missing models", plan.missing_models),
                         ("missing skeletons",
                          [s + "   <- " + (", ".join(plan.skeleton_models.get(s, []))
                                           or "?")
                           + ("  [SOLDIER line]" if s in soldier_skels else "")
                           for s in plan.missing_skeletons]),
                         ("missing weapon skeletons",
                          [s + "   <- " + ", ".join(plan.weapon_skeleton_models.get(s, []))
                           for s in plan.missing_weapon_skeletons]),
                         ("missing assets", plan.missing_assets),
                         ("excluded secondaries", plan.excluded_secondaries)):
        if names:
            block(f"  {label} ({len(names)}):", names, level=logging.DEBUG)
    # Warnings are the one part of the plan that is genuinely worth a console
    # line: they are what the user was told, and a report that disagrees with
    # them is a report about something else.
    if plan.warnings:
        block(f"  warnings ({len(plan.warnings)}):", plan.warnings)


def _compose_edu(plan: TransferPlan, unit) -> Tuple[str, Dict[str, str], List[str]]:
    """The destination's unit files after applying the conflict resolution.

    Returns ``(EDU text or "", {M2TWEOP file: text}, [EOP files to remove])``. The
    EDU text is "" only when nothing about that file changes - which happens when
    the unit is written as an M2TWEOP unit and did not replace an EDU unit.

    Overwriting is the case that needs care: the unit being replaced can live in
    the EDU while the replacement is going to an EOP file (or the other way
    round), so the old block has to be taken out of *its* file rather than out of
    whichever file the new one lands in.
    """
    dest = plan.dest
    block = _build_unit_block(plan, unit)

    # Replacing rewrites one unit IN PLACE: the new block goes exactly where the
    # old one was, in the file it was already in, keeping the blank lines and
    # section banner that followed it. Nothing is appended and nothing moves, so
    # a modder's own EDU layout survives the swap.
    if plan.replace_type:
        replaced = dest.edu.by_type().get(plan.replace_type)
        stand_in = dc_replace(replaced,
                              raw=block + edu_mod.trailing_filler(replaced.raw))
        units = [stand_in if u.type == plan.replace_type else u for u in dest.edu.units]
        split = eop.compose(dest, units)
        return split.main, dict(split.files), list(split.removed)

    overwriting = plan.unit_conflict and plan.options.on_conflict == "overwrite"
    kept = [u for u in dest.edu.units if u.type != plan.unit_type] if overwriting \
        else list(dest.edu.units)
    split = eop.compose(dest, kept)
    edu_text, eop_texts = split.main, dict(split.files)
    removes = list(split.removed)

    if plan.eop_file:
        # its own file: the removal of an emptied file it is about to rewrite is
        # not a removal at all, so take it back off that list
        removes = [r for r in removes if r != plan.eop_file]
        preamble = (dest.edu.eop_preambles.get(plan.eop_file, "")
                    if plan.eop_file in dest.edu.eop_preambles else "")
        base = eop_texts.get(plan.eop_file)
        if base is None and plan.eop_file != plan.eop_replaced:
            eop_texts[plan.eop_file] = eop.unit_file_text(preamble, block)
        else:
            body = (base if base is not None
                    else eop.unit_file_text(preamble, "")).rstrip("\r\n")
            eop_texts[plan.eop_file] = (body + "\n\n\n" if body else "") + block
        return edu_text, eop_texts, removes

    # the EDU: append after exactly two blank lines, regardless of how the
    # existing file happened to end
    text = (edu_text or dest.edu.to_text()).rstrip("\r\n") + "\n" + "\n\n"
    return text + block, eop_texts, removes


def _base_record(plan: TransferPlan, applied: bool, transfer_id: str = "",
                 note: str = "") -> Dict:
    return {
        "id": transfer_id or config.new_transfer_id(),
        "when": __import__("time").strftime("%Y-%m-%d %H:%M:%S"),
        "source": plan.source.name,
        "source_root": str(plan.source.root),
        "dest": plan.dest.name,
        "dest_root": str(plan.dest.root),
        "unit_type": plan.unit_type,
        "resolved_type": plan.resolved_type,
        # a models-only run is not a unit transfer, and the history says which it
        # was: the same record shape, read differently
        "action": "mount" if plan.mount_only else "models" if plan.models_mode else "",
        "options": asdict(plan.options),
        "applied": applied,
        "undone": False,
        "note": note,
        "summary": plan.summary(),
        "warnings": list(plan.warnings) + [f"animation missing: {s}" for s in plan.missing_skeletons]
        + [f"weapon animation missing: {s}" for s in plan.missing_weapon_skeletons],
    }


def _invalidate(mod: Mod):
    """Every cached read of this mod is now stale - see :meth:`Mod.drop_caches`."""
    mod.drop_caches()


# --------------------------------------------------------------------------
class UndoRefused(ValueError):
    """The job cannot be taken back whole, so nothing of it was: the sentence says why."""


def _check_backups(rec: Dict) -> None:
    """Every backup ``rec``'s undo puts back is there, or :class:`UndoRefused`. Asked
    before a file is touched: with the backup gone an undo used to restore nothing,
    delete what the job had made, and mark it undone (up to 2.5.6)."""
    man, root = rec.get("manifest") or {}, Path(rec.get("backup_root") or "")
    kept = [(rel, root / "data" / rel) for rel in man.get("backed_up", [])]
    kept += [(e.get("path", ""), Path(e.get("backup", ""))) for e in man.get("ext_backed_up") or []]
    kept += [(path, Path(b)) for path, b in man.get("outside_backed_up", [])]
    for rel, backup in kept:
        if not backup.is_file():
            raise UndoRefused(_i18n.msg("eng.transfer.undo_backup_gone", "Not undone, and nothing was changed: the backup of {rel} is gone. It should be at {backup}", rel=rel, backup=backup))


def undo(transfer_id: str, text: bool = True) -> Dict:
    """Revert an applied transfer using its backup manifest. ``text``: bring the
    compiled text back in step as well."""
    entries = config.load_log()
    rec = next((e for e in entries if e.get("id") == transfer_id), None)
    if rec is None:
        raise KeyError(_i18n.msg("eng.transfer.no_transfer_with_id", "no transfer with id {transfer_id}", transfer_id=transfer_id))
    if not rec.get("applied") or rec.get("undone"):
        return rec
    _check_backups(rec)
    _put_back(Path(rec["dest_root"]) / "data", Path(rec.get("backup_root", "")),
              rec.get("manifest", {}))
    if text:
        _recompile_text(rec)
    # the files just put back went round the write helpers, so the mod's
    # change set is told directly (Phase 52)
    from . import changesets
    changesets.undone(rec)

    config.update_log(transfer_id, undone=True)
    rec["undone"] = True
    rec["refs_dropped"] = _drop_orphan_pools(rec)
    return rec


def _recompile_text(rec: Dict) -> None:
    """The compiled ``.strings.bin`` of every text file an undo put back, made
    from it again: the game reads that one, and went on showing the undone text.
    One the job kept a copy of is back already, byte for byte."""
    if not config.load_settings().get("clear_strings_bin", True):
        return
    from . import cleaner
    manifest = rec.get("manifest", {})
    done = {str(r).replace("\\", "/").lower() for k in ("backed_up", "created") for r in manifest.get(k, [])}
    for rel in manifest.get("backed_up", []):
        rel = str(rel).replace("\\", "/")
        made = rel + ".strings.bin"
        if rel.lower().startswith("text/") and rel.lower().endswith(".txt") and made.lower() not in done \
                and (Path(rec["dest_root"]) / "data" / made).is_file():
            cleaner.refresh_strings_bin(rec["dest_root"], "data/" + made)


def _drop_orphan_pools(rec: Dict) -> int:
    """After an undo: when the unit the job wrote is gone from the EDU, the
    recruit and mercenary lines naming it go too (pooled by hand after the
    transfer, they would otherwise name a unit the stock engine refuses).
    Backed up beside the job's own backups. Returns how many were taken."""
    # every kind of change is undone through here and names something in
    # resolved_type; only a unit transfer's record carries its options
    if rec.get("action") or "bring_animations" not in (rec.get("options") or {}):
        return 0
    unit_type = (rec.get("resolved_type") or "").strip()
    if not unit_type or not rec.get("dest_root"):
        return 0
    from . import unitrefs
    try:
        dest = Mod(Path(rec["dest_root"]))
        if any(u.type == unit_type for u in dest.edu.units):
            return 0
        texts, dropped, _left = unitrefs.drop_refs(dest, unit_type)
        if texts:
            unitrefs.write_refs(texts, Path(rec.get("backup_root", "")) / "undo_pools", {})
    except Exception as e:                                   # noqa: BLE001
        caught("UNDO   could not check the pools naming %r: %s", unit_type, e)
        return 0
    if dropped:
        log.info("UNDO   %d recruitment line(s) naming %r taken out", len(dropped), unit_type)
    return len(dropped)


def _put_back(data: Path, backup_root: Path, manifest: Dict) -> None:
    """Every file in ``manifest`` back as it was: :func:`undo`'s work, and a
    failed :func:`apply_transfer`'s, which has the same manifest half filled."""
    dest_root = data.parent

    # Phase 81: a port appended to the animation packs. Each .dat is truncated
    # back to the length it had, every one checked first; a .dat the game or
    # another tool has rewritten since refuses the whole undo, before anything
    # below is touched
    if manifest.get("appended"):
        from . import animpack
        animpack.undo_appended(data, manifest["appended"])
    # Phase 85: a compaction. The packs it replaced come back from the mod's
    # .ut_compacted folder, refused when the packs were written since
    if manifest.get("compacted"):
        from . import packhouse
        packhouse.undo(dest_root, manifest["compacted"])

    # 130h: files moved inside the mod go back where they were, newest first,
    # and the folders the moves made are taken away again once empty
    made = set()
    for old, new in reversed(manifest.get("moved", [])):
        src, dst = data / new, data / old
        if src.is_file() and not dst.exists():
            dst.parent.mkdir(parents=True, exist_ok=True)
            config.replace(src, dst)
            made.add(src.parent)
    for d in sorted(made, key=lambda p: len(p.parts), reverse=True):
        while d != data and data in d.parents:
            try:
                d.rmdir()
            except OSError:
                break
            d = d.parent

    # restore overwritten files
    for rel in manifest.get("backed_up", []):
        bpath = backup_root / "data" / rel
        if bpath.exists():
            target = data / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(bpath, target)
    # delete created files, and the folders that leaves empty (Phase 84 writes
    # its loose files into folders of their own, ported/<tag>/...)
    emptied = set()
    for rel in manifest.get("created", []):
        target = data / rel
        try:
            if target.exists():
                target.unlink()
                emptied.add(target.parent)
        except OSError:
            pass
    for d in sorted(emptied, key=lambda p: len(p.parts), reverse=True):
        while d != data and data in d.parents:
            try:
                d.rmdir()
            except OSError:
                break
            d = d.parent
    # M2TWEOP unit files: these are absolute paths outside data/ (often outside
    # the mod), so they carry their own backup location rather than being resolved
    # against `data` like everything above.
    eop.restore_split(manifest)
    # 96e1: files outside the mod's data/ (a script add-on in the game's
    # script/modules), each with its own backup path: put back, or taken away
    for target, bpath in manifest.get("outside_backed_up", []):
        if Path(bpath).exists():
            Path(target).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(bpath, target)
            file_op("RESTORE", Path(target), f"<- {bpath}")
    for target in manifest.get("outside_created", []):
        try:
            Path(target).unlink()
            file_op("DELETE", Path(target), "created by the job undone")
        except OSError:
            pass


def revert_to(transfer_id: str) -> Dict:
    """Roll the destination mod back to its state right AFTER ``transfer_id``.

    Every newer applied-and-not-yet-undone transfer to the *same destination* is
    undone, newest first (so overlapping per-file backups restore in the right
    order). The target transfer and everything before it are left in place - the
    mod ends up exactly as it was when this log entry finished.

    Each intermediate undo restores that transfer's byte-exact backups (EDU /
    localisation / modeldb / overwritten textures) and deletes the files it
    created (moved-in textures), so the whole chain reverts cleanly.
    """
    entries = config.load_log()
    idx = next((i for i, e in enumerate(entries) if e.get("id") == transfer_id), None)
    if idx is None:
        raise KeyError(_i18n.msg("eng.transfer.no_transfer_with_id", "no transfer with id {transfer_id}", transfer_id=transfer_id))
    target = entries[idx]
    dest_root = target.get("dest_root")
    dest_name = target.get("dest")

    # newer transfers to the SAME destination that are still in effect
    newer = [e for e in entries[idx + 1:]
             if e.get("dest_root") == dest_root
             and e.get("applied") and not e.get("undone")]

    # one that cannot go stops the others too: half the way back is no stage at all
    for e in newer:
        _check_backups(e)
    undone_ids: List[str] = []
    for e in reversed(newer):          # newest first
        undo(e["id"])
        undone_ids.append(e["id"])

    return {
        "reverted_to": transfer_id,
        "dest": dest_name,
        "undone_ids": undone_ids,
        "count": len(undone_ids),
    }
