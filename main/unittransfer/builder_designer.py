"""Phase 104 draft service and the Phase 106 stage. Config writes only; the stage feeds the edit and transfer planners."""
from __future__ import annotations
import copy
from . import builder_calculator as calculator, builder_contract as contract
from . import edu, sheet_ops, unit_sheets as sheets

# Placeholder tuple members let the shared mapper preview a detached design.
# This is a preview scaffold, never a new-unit creation template or mod write.
_PREVIEW = """type builder_preview
soldier builder_preview, 1, 0, 1
stat_pri 0, 0, no, 0, 0, melee, simple, piercing, sword, 0, 1
stat_sec 0, 0, no, 0, 0, melee, simple, piercing, sword, 0, 1
stat_pri_armour 0, 0, 0, flesh
stat_health 1, 0
stat_mental 0, normal, trained
stat_cost 1, 0, 0, 0, 0, 0, 1, 1
formation 1, 1, 2, 2, 4, square
stat_ground 0, 0, 0, 0
"""


_ART = (('visual_uniformity', 'Equipment uniformity', ('medium','low','high')),
        ('visual_livery', 'Livery tendency', ('possible','none','likely')),
        ('visual_variation', 'Equipment variation', ('medium','low','high')))


def _art_notes(packet):
    """131e: reforged.js's art direction commentary, appended to the EDU block.
    Every line is a ``;`` comment, so the game never reads it as a field."""
    inputs = contract.effective_inputs(packet)
    if packet['profile']['id'] != 'combat-reforged' or inputs.get('visual_enabled') is not True:
        return ''
    lines = ['', '; Art direction commentary']
    for key, label, allowed in _ART:
        value = inputs.get(key, allowed[0])
        if value not in allowed:
            raise contract.ContractError('input_choice:' + key)
        lines.append('; %s: %s' % (label, value))
    notes = inputs.get('visual_notes', '')
    if not isinstance(notes, str):
        raise contract.ContractError('input_text:visual_notes')
    lines += ['; Modeling notes: ' + n.strip() for n in notes.splitlines() if n.strip()]
    return '\n'.join(lines) + '\n'


def _stage(mod, body):
    """Phase 106: the chosen fields of a design as edits to one live unit.

    Writes nothing. ``unit`` stages onto that unit for the Unit Editor's edit
    planner; ``donor`` stages onto the unit a New unit transfer copies. Only the
    ticked sheet columns change; every other field, tuple member and comment
    of the target stays its own. What the result would need and the mod lacks
    is listed in ``missing`` for the UI to show before anything is written.
    """
    uid, donor, fields = body.get('unit') or '', body.get('donor') or '', body.get('fields')
    target = uid or donor
    units = sheets.live_units(mod)
    if not isinstance(target, str) or bool(uid) == bool(donor) or target not in units:
        raise contract.ContractError('unit_identity')
    result = service(mod, 'preview', {'design': body.get('design'), 'unit': target})
    native = result['native']
    if (not isinstance(fields, list) or not fields
            or any(not isinstance(f, str) or f not in native for f in fields)):
        raise contract.ContractError('designer_field')
    unit = units[target]
    chosen = {f: native[f] for f in fields}
    before = sheets.fields_of(unit)
    # Phase 108: a mod's own tags the designer's vocabulary cannot hold (an EOP
    # custom attribute) stay on the unit, each after the unit's own tag it
    # followed, so a design that changes nothing else changes nothing.
    for f in fields:
        allowed = contract._LIST_VOCAB.get(f)
        if allowed is None:
            continue
        own = sheet_ops.value_of(before, sheet_ops.FIELDS[f]) or []
        merged = list(chosen[f])
        for i, tag in enumerate(own):
            if tag in allowed or tag in merged:
                continue
            kept = [t for t in own[:i] if t in merged]
            merged.insert(merged.index(kept[-1]) + 1 if kept else 0, tag)
        chosen[f] = merged
    overrides, removals = sheet_ops.field_changes(unit, chosen)
    changes = [{'column': f, 'before': sheet_ops.value_of(before, sheet_ops.FIELDS[f]), 'after': chosen[f]}
               for f in fields]
    missing = []
    model = (unit.soldier_model or '').lower()
    if model and mod.modeldb.get(model) is None:
        missing.append({'kind': 'model', 'name': model})
    missile = str(chosen.get('missile', 'no')).strip()
    if missile not in ('', 'no') and mod.projectile_def(missile) is None:
        missing.append({'kind': 'projectile', 'name': missile})
    category = str(chosen.get('category', unit.category or '')).lower()
    if category == 'cavalry' and not unit.mount:
        missing.append({'kind': 'mount', 'name': ''})
    elif unit.mount and mod.mount_def(unit.mount) is None:
        missing.append({'kind': 'mount', 'name': unit.mount})
    if donor:
        # A transfer has no field removal; the user removes it in the editor after.
        missing += [{'kind': 'removal', 'name': key} for key in removals]
    return {'mode': 'edit' if uid else 'new', 'target': target,
            'profile': result['design']['profile']['id'],
            'field_overrides': overrides, 'remove_fields': removals,
            'changes': changes, 'missing': missing}


def service(mod, action, body=None):
    """Preview pure calculations or save packets in the existing sheet project.

    An existing unit uses its Phase 102 attachment. builder_new_design stores
    one detached draft per mod without assigning a fictional unit identity.
    Revision and source checks use the same lock and config writer as sheets.
    """
    body = body or {}
    if action in ('import', 'export'):
        from . import builder_projects
        if action == 'import':
            return {'design':builder_projects.read(body.get('text'), body.get('design'))}
        fmt = body.get('format')
        if fmt in ('project', 'presets', 'upstream'):
            return builder_projects.json_export(body.get('design'), fmt)
        if fmt == 'ss64_header':
            return builder_projects.ss64_export(None, None, header=True)
        if fmt == 'mercs':
            return builder_projects.merc_snippets(body.get('design'), body.get('unit', ''))
        if fmt not in ('edu', 'csv', 'ss64', 'runtime'):
            raise contract.ContractError('project_format')
        result = service(mod, 'preview', body)
        if fmt == 'csv':
            return builder_projects.csv_export(result, body.get('unit', ''))
        if fmt == 'ss64':
            return builder_projects.ss64_export(result, result['design'], body.get('unit', ''))
        if fmt == 'runtime':
            return builder_projects.runtime_json(result, result['design'], body.get('unit', ''))
        return {'name':'builder.edu.txt','mime':'text/plain','text':result['edu']}
    if action == 'stage':
        return _stage(mod, body)
    if action in ('merc_load', 'merc_plan', 'merc_apply'):
        from . import builder_mercs
        return builder_mercs.service(mod, action, body)
    if action not in ('load', 'preview', 'save'):
        raise contract.ContractError('designer_action')
    uid = body.get('unit', '')
    if not isinstance(uid, str):
        raise contract.ContractError('unit_identity')
    units = sheets.live_units(mod)
    if uid and uid not in units:
        raise contract.ContractError('unit_identity')
    if action == 'preview':
        packet = contract.validate_design(body.get('design'))
        engine = 'eop' if getattr(mod, 'eop_dirs', []) else 'vanilla'
        result = calculator.calculate(packet, engine_rules=calculator.load_engine_rules(mod, profile=engine))
        # Reuse the native mapper and EDU editor, including donor comments and
        # untouched tuple members. Detached previews explicitly use placeholders.
        raw = units[uid].raw if uid else _PREVIEW
        present = sheets.fields_of(edu.parse_text(raw).units[0])
        for key, value in edu.block_fields(_PREVIEW):
            if key != 'type' and key not in present:
                raw = edu.set_field(raw, key, value)
        unit = edu.parse_text(raw).units[0]
        changes, removals = sheet_ops.field_changes(unit, result['native'])
        result['edu'] = edu.apply_field_edits(raw, changes, removals) + _art_notes(packet)
        result['design'] = packet
        return result
    with sheets._LOCK:
        project = sheets.load_project(mod, persist_migration=False)
        before = sheets.revision(project)
        token = sheets.source_token(mod)
        if action == 'save':
            if body.get('revision') != before or body.get('source_token') != token:
                raise contract.ContractError('designer_stale')
            packet = contract.validate_design(body.get('design'))
            if uid:
                project = contract.attach_design(mod, project, uid, packet)
            else:
                project['builder_new_design'] = packet
            sheets.save_project(mod, project, before)
        packet = (project['units'].get(uid, {}).get('builder_design') if uid
                  else project.get('builder_new_design'))
        if packet is not None:
            packet = contract.validate_design(packet)
        result = {'design':packet, 'revision':sheets.revision(project), 'source_token':token}
        if action == 'load':
            fields = sheets.fields_of(units[uid]) if uid else {}
            result.update(tables=copy.deepcopy(calculator._TABLES),
                          defaults={'unit_category':'Martial Nobility','quality':'Average',
                                    'category':'infantry','class':'heavy','equipment_grade':'common',
                                    'pri_preset':'arming_sword','sec_preset':'none',
                                    'armour_preset':'unarmored','armour_weight':'medium',
                                    'offhand':'empty','origin':'Western European',
                                    'bible_formation_auto':True,
                                    # The original's own boxes start at 75 and 100 (131b).
                                    'cost_wpn':75,'cost_arm':100},
                          native={k:v for k,d in sheet_ops.FIELDS.items()
                                  if (v := sheet_ops.value_of(fields,d)) is not None})
        return result
