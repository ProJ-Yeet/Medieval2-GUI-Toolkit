"""Plans, units and log entries in the shape the page draws them in."""
from __future__ import annotations

import time
from dataclasses import asdict
from typing import Dict

from . import config, eop as _eop, marks, stratmap
from .logutil import log
from .mod import Mod
from .registry import _engine_groups, _mounted_engine_class
from .transfer import TransferOptions

def _unit_payload(m: Mod, u) -> dict:
    loc = m.loc.get(u.dictionary)
    disp = (loc.name.strip() if loc and loc.name else "") or u.type
    return {
        "type": u.type, "dictionary": u.dictionary, "name": disp,
        "category": u.category, "kind": u.kind(),
        "class": u.class_type, "ownership": u.ownership,
        "eras": {"0": u.era0, "1": u.era1, "2": u.era2},
        "attributes": u.attributes, "mercenary": u.mercenary_unit,
        "pri_attr": u.stat_pri_attr, "sec_attr": u.stat_sec_attr, "formations": u.formations,
        "models": u.model_names(),
        # the soldier line's model and the armour-upgrade list separately: when the
        # upgrade list is nothing but the soldier model, "armour upgrades from the
        # source" names no model of its own and the composer ties the two rows
        # together (see transfer._follow_soldier_upgrades)
        "soldier_model": u.soldier_model, "armour_ug_models": u.armour_ug_models,
        "officers": u.officers, "mount": u.mount,
        # crew = ship / engine / mounted_engine / animal (drives the "Crew"
        # transfer option, greyed out when the unit has none). These name entries
        # in descr_ship / descr_engines / descr_mounted_engines / descr_animals,
        # NOT battle models - the siege engine is resolved separately below.
        "crew": [x for x in (u.ship, u.engine, u.mounted_engine, u.animal) if x],
        # siege engine: the descr_engines.txt / descr_mounted_engines.txt entry
        # this unit drives, and how many blocks + model groups it spans.
        "engine": u.engine, "mounted_engine": u.mounted_engine,
        "engine_groups": _engine_groups(m, u),
        # a mounted engine has no model groups: its `class` is the skeleton name
        "engine_class": _mounted_engine_class(m, u),
        # projectile(s) the unit fires (stat_pri/stat_sec slot 3); [] for melee.
        "projectiles": u.projectiles(),
        "has_card": m.find_unit_card(u) is not None,
        # 100c: the factions that wear a card of their own, and the folder a
        # card_pic_dir pins them all to
        "card_facs": m.own_card_factions(u), "card_pin": u.card_pic_dir or "",
        "has_info": m.find_unit_info(u) is not None,
        # M2TWEOP unit: defined in one of the extender's own files rather than in
        # data/export_descr_unit.txt. The UI badges these, and the 500-unit cap
        # does not apply to them.
        "eop": u.is_eop,
        "eop_file": _eop.rel_to_root(m, u.eop_file) if u.is_eop else "",
    }


#: How many log entries one page carries.
LOG_PAGE = 40
#: A summary longer than this is cut for the LIST. Nothing is lost - the whole
#: record is still in `config/transfers.json`, and the diagnostic log has the
#: detail - but one 310 KB entry (a mod-wide cleanup's file-by-file account) must
#: not decide how long the log takes to open.
LOG_SUMMARY_CAP = 4000
#: Dropped from a listed entry. `manifest` is the backup bookkeeping undo reads
#: server-side; the page has never used it, and it is most of the file's weight.
LOG_LIST_DROP = ("manifest",)


def log_page(mode: str = "", offset: int = 0, limit: int = LOG_PAGE) -> dict:
    """One page of the transfer log, newest first, plus what the filter needs.

    The log used to be sent whole, and the panel built HTML for every entry in
    it: 480 entries, 1.1 MB of JSON and 600 KB of markup for a screen that shows
    about six. It also has to be read off disk first, which on a machine where
    `config/` is inside OneDrive is where the "opening the log takes minutes"
    report comes from.

    `counts` is over the WHOLE log (a filter has to say what it would show), and
    `newer_count` is computed here because it needs the whole log too - it is
    what "Revert to here" reverts, and the page must not have to hold 480 entries
    to work out one number.
    """
    entries = config.load_log()
    counts: Dict[str, int] = {}
    for e in entries:
        counts[e.get("mode") or "transfer"] = counts.get(e.get("mode") or "transfer", 0) + 1

    # "how many applied, not-yet-undone writes to this same mod came after it"
    newer: Dict[str, int] = {}
    seen: Dict[str, int] = {}
    for e in reversed(entries):                       # newest first
        key = e.get("dest_root") or ""
        newer[e.get("id") or ""] = seen.get(key, 0)
        if e.get("applied") and not e.get("undone"):
            seen[key] = seen.get(key, 0) + 1

    picked = [e for e in reversed(entries)
              if not mode or (e.get("mode") or "transfer") == mode]
    total = len(picked)
    offset = max(0, offset)
    page = picked[offset:offset + max(1, limit)]

    out = []
    for e in page:
        item = {k: v for k, v in e.items() if k not in LOG_LIST_DROP}
        summary = item.get("summary") or ""
        if len(summary) > LOG_SUMMARY_CAP:
            item["summary"] = summary[:LOG_SUMMARY_CAP]
            item["summary_cut"] = len(summary) - LOG_SUMMARY_CAP
        item["newer_count"] = newer.get(e.get("id") or "", 0)
        out.append(item)
    return {"entries": out, "total": total, "offset": offset, "limit": limit,
            "counts": counts, "grand_total": len(entries), "mode": mode}


def build_units_response(m: Mod) -> dict:
    started = time.perf_counter()
    units = [_unit_payload(m, u) for u in m.edu.units]
    factions = sorted({f for u in m.edu.units for f in u.ownership})
    # Which units have no card is worth saying plainly: a blank card in the grid
    # is either "this mod ships no art for it" or "the conversion failed", and
    # those look identical on screen. Read off the payloads, which have just
    # looked every card up - not a second find_unit_card per unit for a log line.
    cardless = [p["type"] for p in units if not p["has_card"]]
    log.info("UNITS  %s: %d units, %d with a card, %d factions in %.2fs",
             m.name, len(units), len(units) - len(cardless), len(factions),
             time.perf_counter() - started)
    if cardless:
        log.debug("UNITS  %s: %d units ship no unit card: %s", m.name, len(cardless),
                  ", ".join(cardless)[:800])
    return {
        "mod": m.name,
        "factions": factions,
        # M2TWEOP state, so the picker can show the badge legend and the settings
        # panel can say whether the folders were configured or auto-detected
        "eop_dirs": [str(p) for p in m.eop_dirs],
        "eop_configured": [str(p) for p in _eop.configured_dirs(m)],
        "eop_count": len(m.edu.eop_units),
        "edu_count": len(m.edu.main_units),
        "faction_names": {f: m.faction_names.get(f.lower(), "") for f in factions},
        # "categories" is the refined kind (cavalry split into Cavalry /
        # Cavalry_Lance / Cavalry_Archer) - it drives the filter and the base picker.
        "categories": sorted({u.kind() for u in m.edu.units if u.kind()}),
        # 135: what has been marked to do later, by unit type
        "marks": marks.load(m),
        "classes": sorted({u.class_type for u in m.edu.units if u.class_type}),
        "units": units,
    }


def _edit_payload(plan) -> dict:
    """Preview shape of an edit plan (never the whole rewritten files -
    the modeldb alone is 20+ MB on a big mod)."""
    return {
        "mod": plan.mod.name,
        "unit_type": plan.unit_type,
        "resolved_type": plan.resolved_type,
        "resolved_dict": plan.resolved_dict,
        "action": "delete" if plan.request.delete else "edit",
        "changes": plan.changes,
        "warnings": plan.warnings,
        "errors": plan.errors,
        "files_written": ([f for f, on in (("export_descr_unit.txt", plan.edu_text),
                                           ("text/export_units.txt", plan.loc_text),
                                           ("unit_models/battle_models.modeldb",
                                            plan.modeldb_touched)) if on]),
        # every other file a `type` rename reaches, with how many lines in each
        "ref_counts": [{"file": f, "hits": n} for f, n in plan.ref_counts],
        "copies": [rel for _src, rel in plan.copies],
        "icon_copies": [rel for _src, rel in plan.icon_copies]
                       + [rel for _src, rel in plan.icon_converts],
        "deletes": list(plan.deletes),
        "new_entries": [n for n, _r, _p in plan.new_entries],
        "entry_updates": sorted(plan.entry_updates.keys()),
        "entry_renames": plan.entry_renames,
        "entry_deletes": list(plan.entry_deletes),
        "summary": plan.summary(),
    }


def _cleanup_payload(plan) -> dict:
    """Preview shape of a cleanup plan (file lists capped - a big mod exports
    thousands of files and the browser only needs enough to show the user)."""
    return {
        "mod": plan.mod.name,
        "target": str(plan.target or ""),
        "entry_deletes": list(plan.entry_deletes),
        "merges": [{"entry": a, "into": b} for a, b in plan.merges],
        "mount_deletes": list(plan.mount_deletes),
        "edu_rewritten": bool(plan.edu_text),
        "mounts_rewritten": bool(plan.mount_text),
        "export_count": len(plan.exports),
        "exports": [rel for _src, rel in plan.exports[:300]],
        "kept_files": plan.kept_files[:60],
        "kept_count": len(plan.kept_files),
        "orphan_count": plan.orphan_count,
        "orphan_bytes": plan.orphan_bytes,
        "changes": plan.changes,
        "warnings": plan.warnings,
        "errors": plan.errors,
        "summary": plan.summary(),
    }


def _strat_payload(plan) -> dict:
    """Preview shape of a strat-map cleanup plan - the same fields the BMDB one
    answers with wherever the two mean the same thing, so the page's plan box is
    one function rather than two that drift."""
    return {
        "mod": plan.mod.name,
        "target": str(plan.target or ""),
        "file": stratmap.REL,
        "entry_deletes": list(plan.entry_deletes),
        "file_rewritten": bool(plan.strat_text),
        "export_count": len(plan.exports),
        "exports": [rel for _src, rel in plan.exports[:300]],
        "kept_files": plan.kept_files[:60],
        "kept_count": len(plan.kept_files),
        "orphan_count": plan.orphan_count,
        "orphan_bytes": plan.orphan_bytes,
        "changes": plan.changes,
        "warnings": plan.warnings,
        "errors": plan.errors,
        "summary": plan.summary(),
    }


def _cards_payload(plan) -> dict:
    """Preview shape of a card cleanup plan. File lists capped: consolidating a
    big mod's info cards moves three thousand files and the browser needs enough
    to show what is happening, not all of it."""
    return {
        "mod": plan.mod.name,
        "target": str(plan.target or ""),
        "removed": plan.removed,
        "consolidated": plan.consolidated,
        "freed": plan.freed,
        "copy_count": len(plan.copies),
        "copies": [rel for _src, rel in plan.copies[:200]],
        "export_count": len(plan.exports),
        "exports": [rel for _src, rel in plan.exports[:300]],
        "delete_count": len(plan.deletes),
        "changes": plan.changes,
        "warnings": plan.warnings,
        "errors": plan.errors,
        "summary": plan.summary(),
    }


def _sound_payload(plan) -> dict:
    """Preview shape of a voice-edit plan (never the whole rewritten voice bank -
    it is a megabyte of text the browser has no use for)."""
    return {
        "mod": plan.mod.name,
        "count": len(plan.ops),
        "eds_rewritten": bool(plan.eds_text),
        "edu_rewritten": bool(plan.edu_text),
        "changes": plan.changes,
        "warnings": plan.warnings,
        "errors": plan.errors,
        "summary": plan.summary(),
    }


def _building_payload(plan) -> dict:
    """Preview shape of a building-edit plan.

    Like the voice-edit preview, the rewritten file itself is deliberately left
    out - the EDB is 17k lines and the page only needs the change list."""
    return {
        "mod": plan.mod.name,
        "line": plan.line,
        "edb_rewritten": bool(plan.edb_text),
        "loc_rewritten": bool(plan.loc_text),
        "edu_rewritten": bool(plan.edu_text or plan.eop_texts),
        "modeldb_rewritten": bool(plan.modeldb_text),
        "changes": plan.changes,
        "warnings": plan.warnings,
        "errors": plan.errors,
        "summary": plan.summary(),
        # only a new tree carries these: it is the one building edit that has
        # something to say about art, and it says it rather than writing it
        "created": plan.created,
        "slots": plan.slots,
    }


def _sprite_prep_payload(plan) -> dict:
    return {
        "mod": plan.mod.name,
        "method": plan.request.method,
        "known": plan.known,
        "unknown": plan.unknown,
        "mounts": plan.mounts,
        "script_path": str(plan.script_path) if plan.script_path else "",
        "export_dir": str(plan.export_dir) if plan.export_dir else "",
        "cfg_edit": plan.cfg_edit,
        "lua": plan.lua,
        "warnings": plan.warnings,
        "summary": plan.summary(),
    }


def _sprite_convert_payload(plan) -> dict:
    return {
        "mod": plan.mod.name,
        "sets": [{"stem": s.stem, "model": s.model, "faction": s.faction,
                  "sheets": len(s.sheets)} for s in plan.sets],
        "install_dir": str(plan.install_dir) if plan.install_dir else "",
        "incomplete": plan.incomplete,
        "warnings": plan.warnings,
        "summary": plan.summary(),
    }


def _options_from(d: dict) -> TransferOptions:
    return TransferOptions(
        include_officers=bool(d.get("include_officers", True)),
        include_mount=bool(d.get("include_mount", True)),
        include_crew=bool(d.get("include_crew", True)),
        include_projectile=bool(d.get("include_projectile", True)),
        include_engine=bool(d.get("include_engine", True)),
        exclude_models=[str(m).lower() for m in (d.get("exclude_models") or [])],
        eop_target=d.get("eop_target", "auto"),
        banner_mode=("swap" if d.get("banner_mode") == "swap" else "port"),
        own_skins_only=bool(d.get("own_skins_only")),
        faction_map={str(k): str(v or "") for k, v in (d.get("faction_map") or {}).items()},
        mount_skins={str(k).lower(): str(v or "").lower() for k, v in (d.get("mount_skins") or {}).items()},
        import_effects=bool(d.get("import_effects")),
        set_recruitment=bool(d.get("set_recruitment")),
        on_conflict=d.get("on_conflict", "rename"),
        new_type=d.get("new_type") or None,
        new_dictionary=d.get("new_dictionary") or None,
        new_name=d.get("new_name") or None,
        base_type=d.get("base_type") or None,
        mode=d.get("mode", "new"),
        replace_type=d.get("replace_type") or None,
        models_only=[str(m).lower() for m in (d.get("models_only") or [])],
        import_card=bool(d.get("import_card", False)),
        import_info_card=bool(d.get("import_info_card", False)),
        soldier_from=d.get("soldier_from", "source"),
        officer_from=d.get("officer_from", "source"),
        mount_from=d.get("mount_from", "source"),
        crew_from=d.get("crew_from", "source"),
        upgrade_from=d.get("upgrade_from", "source"),
        import_mount_with_base=bool(d.get("import_mount_with_base", True)),
        import_officers_with_base=bool(d.get("import_officers_with_base", True)),
        bring_animations=bool(d.get("bring_animations", True)),
        keep_rebuildable=bool(d.get("keep_rebuildable", True)),
        field_overrides=dict(d.get("field_overrides") or {}),
        asset_conflict=d.get("asset_conflict", "mod_folder"),
        asset_reroute_dir=d.get("asset_reroute_dir") or None,
        icon_conflict=d.get("icon_conflict", "use_existing"),
        engine_conflict=d.get("engine_conflict", "use_existing"),
        make_mercenary=bool(d.get("make_mercenary", False)),
        merc_icons=bool(d.get("merc_icons", False)),
        sound_mode=d.get("sound_mode", "base"),
        sound_donor=d.get("sound_donor") or None,
    )


def _plan_payload(plan) -> dict:
    return {
        "unit_type": plan.unit_type,
        "resolved_type": plan.resolved_type,
        "resolved_dict": plan.resolved_dict,
        # what the player will see the unit called ("" = the source's own name)
        "resolved_name": plan.resolved_name,
        "unit_conflict": plan.unit_conflict,
        # the destination type already using this unit's dictionary ("" = none)
        "dict_conflict": plan.dict_conflict,
        # True when the TYPE itself is taken, not just the dictionary
        "type_conflict": plan.unit_conflict and not (
            plan.dict_conflict and plan.unit_type not in plan.dest.edu.by_type()),
        "skipped": plan.skipped,
        "on_conflict": plan.options.on_conflict,
        "base_type": plan.options.base_type or "",
        # "replace an existing unit": the destination unit rewritten in place
        # ("" in the normal mode). The composer uses it to say what happened and
        # to keep the 500-unit banner honest - a replacement adds no unit.
        "mode": plan.options.mode,
        # "battle-model entries only": no unit is written at all, so the composer
        # drops every panel that describes one and the summary reads differently
        "models_mode": plan.models_mode,
        "models_only": list(plan.options.models_only),
        "replace_type": plan.replace_type,
        "import_card": plan.options.import_card,
        "import_info_card": plan.options.import_info_card,
        "soldier_from": plan.options.soldier_from,
        "base_field_groups": list(dict.fromkeys(plan.base_field_groups)),
        "base_error": plan.base_error,
        "option_error": plan.option_error,
        "errors": list(plan.errors),
        "model_actions": [asdict(a) for a in plan.model_actions],
        "add_count": len(plan.add_entries),
        "asset_count": len(plan.asset_files),
        "icon_count": len(plan.icon_files),
        "asset_conflicts": [asdict(c) for c in plan.asset_conflicts],
        "asset_conflict": plan.options.asset_conflict,
        "icon_conflict": plan.options.icon_conflict,
        "mercenary": plan.mercenary,
        "sound_mode": plan.options.sound_mode,
        "sound_action": plan.sound_action,
        "sound_donor": plan.sound_donor,
        "sound_accent": plan.sound_accent,
        "sound_class": plan.sound_class,
        "sound_detail": plan.sound_detail,
        "mount_action": plan.mount_action,
        "mount_name": plan.mount_name,
        "mount_from_base_import": plan.mount_from_base_import,
        "mount_anim_donor": plan.mount_anim_donor,
        "mount_skeletons_swapped": plan.mount_skeletons_swapped,
        "officer_from_base_import": plan.officer_from_base_import,
        "officer_anim_donor": plan.officer_anim_donor,
        "officer_skeletons_swapped": plan.officer_skeletons_swapped,
        "projectile_actions": [{"name": n, "action": a, "detail": d}
                               for n, a, d in plan.projectile_actions],
        "projectile_effects_blanked": plan.projectile_effects_blanked,
        # what the M2EX destinations carry across instead of blanking
        "effect_actions": [{"name": n, "action": a, "detail": d}
                           for n, a, d in plan.effect_actions],
        "effect_assets": plan.effect_assets,
        # 92d: the banners the unit carries that the destination has not got
        "banner_actions": [{"kind": k, "name": n, "action": a, "detail": d}
                           for k, n, a, d in plan.banner_actions],
        # which destination faction each source faction lands as, and the
        # destination's factions to pick from, both with their in-game names
        "faction_rows": plan.faction_rows,
        "mount_skin_rows": plan.mount_skin_rows,
        "dest_factions": [{"code": f, "name": plan.dest.faction_names.get(f.lower(), "")}
                          for f in (plan.dest.faction_cultures if plan.faction_rows else [])],
        # 92c
        "skins_kept": plan.skins_kept, "skins_dropped": plan.skins_dropped,
        "skins_saved_files": plan.skins_saved_files,
        "skins_saved_bytes": plan.skins_saved_bytes,
        # 92b
        "recruit_pools": [{"line": a, "level": b, "requires": c}
                          for a, b, c in plan.recruit_pools],
        "recruit_none": plan.recruit_none,
        "recruit_missing_lines": list(plan.recruit_missing_lines),
        "engine_conflict": plan.options.engine_conflict,
        "engine_actions": [{"name": n, "action": a, "detail": d}
                           for n, a, d in plan.engine_actions],
        "engine_skeleton_actions": [{"name": n, "action": a, "detail": d}
                                    for n, a, d in plan.engine_skeleton_actions],
        "engine_assets": plan.engine_assets,
        "engine_vanilla_refs": plan.engine_vanilla_refs,
        "engine_dest_overrides": plan.engine_dest_overrides,
        "reroute_dir": plan.reroute_dir,
        "relocated_count": len(plan.path_map),
        "sprite_renames": plan.sprite_renames,
        # Only EDU units count against the vanilla 500 cap - M2TWEOP units are
        # loaded from the extender's own files, which is the point of them.
        "dest_unit_count": len(plan.dest.edu.main_units),
        "dest_eop_count": len(plan.dest.edu.eop_units),
        "dest_new_units": plan.dest_new_units,
        # M2TWEOP: where this unit's block will be written ("" = the EDU)
        "eop_target": plan.options.eop_target,
        "eop_file": _eop.rel_to_root(plan.dest, plan.eop_file) if plan.eop_file else "",
        "dest_has_eop": bool(plan.dest.eop_dirs),
        "source_is_eop": bool(getattr(
            plan.source.edu.by_type().get(plan.unit_type), "is_eop", False)),
        "excluded_secondaries": plan.excluded_secondaries,
        "missing_models": plan.missing_models,
        "missing_skeletons": plan.missing_skeletons,
        # which copied model asks for each missing skeleton, and the subset the
        # Soldier row owns - the composer warns beside that row, not in general
        "skeleton_models": plan.skeleton_models,
        # 79: weapon skeletons apart, and whether the pack or the modeldb was read
        "missing_weapon_skeletons": plan.missing_weapon_skeletons,
        "weapon_skeleton_models": plan.weapon_skeleton_models,
        "skeletons_from": plan.skeletons_from,
        # 83: the skeletons this transfer brings into the packs, each with what
        # happens to it, and the bytes appended; or why none could be brought
        "anim_port": ({"skeletons": [dict(x.payload(), weapon=x.name in plan.anim_port_weapons)
                                     for x in plan.anim_port.skeletons],
                       "totals": plan.anim_port.totals(), "renames": plan.anim_port.renames,
                       "source_packs": plan.anim_port.source_packs}
                      if plan.anim_port is not None else None),
        "anim_port_error": plan.anim_port_error,
        # 84: the loose files and descr_skeleton.txt blocks that keep them rebuildable
        "anim_loose": plan.anim_loose.payload() if plan.anim_loose is not None else None,
        "soldier_model_name": plan.soldier_model_name,
        "soldier_skeletons_missing": plan.soldier_skeletons_missing(),
        # graded the same way: a missing skeleton is blamed on the slot whose fix
        # is real, and an armour-upgrade one is cosmetic rather than a crash
        "mount_skeletons_missing": plan.mount_skeletons_missing(),
        "officer_skeletons_missing": plan.officer_skeletons_missing(),
        "cosmetic_skeletons_missing": plan.cosmetic_skeletons_missing(),
        "base_soldier_model": plan.base_soldier_model,
        "soldier_anim_changed": list(plan.soldier_anim_changed),
        "missing_assets": plan.missing_assets[:20],
        "rome": plan.rome,
        "warnings": plan.warnings,
        "summary": plan.summary(),
    }


def _log_summary(summary: str) -> None:
    """A finished job's plan summary under its own log line: every line but
    the first (the job's name, which the caller has just logged), indented."""
    for line in summary.splitlines()[1:]:
        line = line.strip()
        if line:
            log.info("   %s", line)
