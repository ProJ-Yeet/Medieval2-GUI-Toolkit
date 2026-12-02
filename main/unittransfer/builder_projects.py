"""Portable draft adapter. Data only, no installed-mod or project-store writes.

Upstream v1 shape: lupinemaverick, pinned revision in builder_contract.
See docs/BUILDER_PROJECTS.md for intentionally different export semantics.
"""
from __future__ import annotations
import copy
import json
from . import builder_contract as contract, builder_calculator as calculator
from . import sheet_interchange as interchange

SCHEMA = 'm2-builder-project'
PRESETS = 'm2-builder-presets'
UPSTREAM = 'combat-reforged-builder'


def _object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise contract.ContractError('project_duplicate')
        result[key] = value
    return result


def _presets(value):
    if not isinstance(value, dict):
        raise contract.ContractError('project_presets')
    # Unknown families/properties are inert JSON and retained for interchange.
    for family, rows in value.items():
        if not isinstance(rows, dict):
            raise contract.ContractError('project_presets')
        if family in calculator._TABLES:
            for row in rows.values():
                if not isinstance(row, list if family == 'loadouts' else dict):
                    raise contract.ContractError('project_preset_row')
    return copy.deepcopy(value)


def read(text, current=None):
    if not isinstance(text, str) or len(text) > 1_000_000:
        raise contract.ContractError('project_size')
    try:
        raw = json.loads(text.lstrip('\ufeff'), object_pairs_hook=_object)
        contract._json(raw)
    except (ValueError, RecursionError) as error:
        raise contract.ContractError('project_json') from error
    if not isinstance(raw, dict) or raw.get('schema') not in (SCHEMA, PRESETS, UPSTREAM):
        raise contract.ContractError('project_schema')
    if type(raw.get('version')) is not int or raw['version'] != 1:
        raise contract.ContractError('project_version')
    if raw['schema'] == SCHEMA:
        if set(raw) != {'schema','version','design'}:
            raise contract.ContractError('project_keys')
        packet = contract.validate_design(raw['design'])
    elif raw['schema'] == PRESETS:
        if set(raw) != {'schema','version','profile','presets'}:
            raise contract.ContractError('project_keys')
        packet = contract.validate_design(current)
        if packet['profile'] != raw['profile']:
            raise contract.ContractError('project_profile')
        for family, rows in _presets(raw['presets']).items():
            packet['presets'].setdefault(family, {}).update(rows)
    else:
        fields = raw.get('fields')
        if not isinstance(fields, dict):
            raise contract.ContractError('project_fields')
        presets = _presets(raw.get('presets', {}))
        if 'weapon_categories' in raw:
            categories = _presets({'weapon_categories':raw['weapon_categories']})
            presets.setdefault('weapon_categories', {}).update(categories['weapon_categories'])
        # Form values are explicit, including zero/false and blank numeric
        # overrides. Blank selects mean inherit, not an unknown profile choice.
        inputs = {k:v for k,v in fields.items() if v != '' or k == 'sec_base_atk'}
        if inputs.get('quality') == 'Standard':
            inputs['quality'] = 'Average'
        packet = {'schema':contract.SCHEMA,'version':1,
                  'profile':{'id':'combat-reforged','revision':contract.SOURCE_REVISION},
                  'inputs':{},'presets':presets,
                  'overrides':{'inputs':inputs,'native':{}},
                  'metadata':{'upstream':raw}}
        # Our exported extension restores native pins/metadata without asking
        # upstream to interpret them. Fields remain authoritative on reimport.
        extension = raw.get('m2_toolkit')
        if extension is not None:
            stored = contract.validate_design(extension)
            if stored['profile'] != packet['profile']:
                raise contract.ContractError('project_profile')
            packet['overrides']['native'] = stored['overrides']['native']
            packet['metadata'] = dict(stored['metadata'], upstream=raw)
    packet = contract.validate_design(packet)
    _presets(packet['presets'])
    calculator.calculate(packet)  # Validate before caller replaces any draft.
    return packet


def json_export(packet, fmt):
    packet = contract.validate_design(packet)
    _presets(packet['presets'])
    calculator.calculate(packet)
    if fmt == 'project':
        raw = {'schema':SCHEMA,'version':1,'design':packet}
    elif fmt == 'presets':
        raw = {'schema':PRESETS,'version':1,'profile':packet['profile'],'presets':packet['presets']}
    elif fmt == 'upstream':
        if packet['profile']['id'] != 'combat-reforged':
            raise contract.ContractError('project_profile')
        raw = copy.deepcopy(packet['metadata'].get('upstream', {}))
        raw.update(schema=UPSTREAM, version=1, fields=contract.effective_inputs(packet),
                   presets=packet['presets'], weapon_categories=packet['presets'].get('weapon_categories', {}))
        # Cached upstream unit is never trusted; omit a stale calculated cache.
        raw.pop('unit', None)
        extension = copy.deepcopy(packet)
        extension['metadata'].pop('upstream', None)
        raw['m2_toolkit'] = extension
    else:
        raise contract.ContractError('project_format')
    return {'name':'builder_'+fmt+'.json','mime':'application/json',
            'text':json.dumps(raw, ensure_ascii=True, indent=2, allow_nan=False)+'\n'}


def csv_export(result, uid=''):
    headers = ['id', *result['native']]
    values = [uid or 'builder_preview', *result['native'].values()]
    table = {'cells':{interchange.column_name(c)+str(r):{'value':v}
                     for r, row in enumerate((headers, values), 1)
                     for c, v in enumerate(row)}}
    return {'name':'builder.csv','mime':'text/csv','text':interchange.write_csv(table)}


# 131d: the original's CSV in SS6.4's column order (SS64_HEADERS, base_v1.5.html).
SS64_HEADERS = [
    'type','display_name','dictionary','category','class','voice_type','accent',
    'soldier_model','soldier_count','soldier_extras','soldier_mass','officers',
    'ship','engine','animal','mount','mount_effect','attributes','move_speed_mod',
    'formation_close_s2s','formation_close_f2b','formation_loose_s2s','formation_loose_f2b',
    'formation_ranks','formation_types','health_man','health_mount',
    'pri_attack','pri_charge','pri_missile','pri_range','pri_ammo',
    'pri_weapon_type','pri_tech','pri_damage','pri_sound','pri_weapon',
    'pri_effect','pri_delay','pri_skel','pri_attr',
    'sec_attack','sec_charge','sec_missile','sec_range','sec_ammo',
    'sec_weapon_type','sec_tech','sec_damage','sec_sound','sec_weapon',
    'sec_effect','sec_delay','sec_skel','sec_attr',
    'stat_ter','stat_ter_attr',
    'armour','def_skill','shield','armour_sound',
    'sec_armour','sec_def_skill','sec_armour_sound',
    'heat','scrub','sand','forest','snow',
    'morale','discipline','training','lock_morale',
    'charge_dist','fire_delay','food',
    'cost_turns','cost_construct','cost_upkeep','cost_weapon_upg',
    'cost_armour_upg','cost_custom','cost_6','cost_7',
    'stat_stl','armour_ug_levels','armour_ug_models',
    'ownership','era_0','era_1','era_2',
    'recruit_priority_offset','banner_faction','banner_holy',
    'quality','category_comment','stat_pri_comment','stat_mental_comment']
_WEAPON = ('attack','charge','missile','range','ammo','weapon_type','tech','damage','sound')


def _edu_rows(text):
    """The EDU block's lines as key -> text, officers and eras kept apart."""
    lines, officers, eras = {}, [], {}
    for raw in text.splitlines():
        line = raw.split(';', 1)[0].strip()
        if not line:
            continue
        key, _, rest = line.partition(' ')
        rest = rest.strip()
        if key == 'officer':
            officers.append(rest)
        elif key == 'era':
            number, _, factions = rest.partition(' ')
            eras[number] = factions.strip() or 'yes'
        elif key == 'banner':
            kind, _, name = rest.partition(' ')
            lines['banner_' + kind] = name.strip()
        else:
            lines[key] = rest
    return lines, officers, eras


def ss64_row(result, packet, uid=''):
    """One SS6.4 CSV row, read from the EDU block the Designer shows."""
    lines, officers, eras = _edu_rows(result['edu'])
    parts = lambda key: [p.strip() for p in lines[key].split(',')] if key in lines else []
    inputs = contract.effective_inputs(packet)
    row = {k: lines.get(k, '') for k in ('dictionary','category','class','voice_type','accent','ship',
                                          'engine','animal','mount','mount_effect','attributes',
                                          'move_speed_mod','stat_ter','stat_ter_attr','stat_stl',
                                          'armour_ug_levels','armour_ug_models','ownership',
                                          'recruit_priority_offset','banner_faction','banner_holy')}
    for key in ('category', 'class'):
        row[key] = row[key] or result['native'].get(key, '')
    row['type'] = uid or lines.get('type', '')
    row['officers'] = '; '.join(officers)
    row.update(zip(('soldier_model','soldier_count','soldier_extras','soldier_mass'), parts('soldier')))
    formation = parts('formation')
    row.update(zip(('formation_close_s2s','formation_close_f2b','formation_loose_s2s',
                    'formation_loose_f2b','formation_ranks'), formation[:5]))
    row['formation_types'] = '; '.join(formation[5:])
    row.update(zip(('health_man','health_mount'), parts('stat_health')))
    for slot, key in (('pri','stat_pri'), ('sec','stat_sec')):
        values = parts(key)
        if not values:
            continue
        effect = values.pop(9) if len(values) == 12 else ''
        row.update(zip([slot+'_'+k for k in _WEAPON], values[:9]))
        row.update({slot+'_effect':effect, slot+'_delay':values[9] if len(values) > 9 else '',
                    slot+'_skel':values[10] if len(values) > 10 else '',
                    slot+'_attr':lines.get(key+'_attr', ''),
                    slot+'_weapon':inputs.get(slot+'_preset', '')})
    row.update(zip(('armour','def_skill','shield','armour_sound'), parts('stat_pri_armour')))
    row.update(zip(('sec_armour','sec_def_skill','sec_armour_sound'), parts('stat_sec_armour')))
    heat = result['explanations'].get('heat', {}).get('result', '')
    row['heat'] = lines.get('stat_heat', int(heat) if isinstance(heat, float) and heat.is_integer() else heat)
    row.update(zip(('scrub','sand','forest','snow'), parts('stat_ground')))
    mental = parts('stat_mental')
    row.update(zip(('morale','discipline','training'), mental))
    row['lock_morale'] = 'true' if 'lock_morale' in mental[3:] else 'false'
    row['charge_dist'] = lines.get('stat_charge_dist', '')
    row['fire_delay'] = lines.get('stat_fire_delay', '')
    row['food'] = lines.get('stat_food', '')
    row.update(zip(('cost_turns','cost_construct','cost_upkeep','cost_weapon_upg','cost_armour_upg',
                    'cost_custom','cost_6','cost_7'), parts('stat_cost')))
    row.update({'era_'+n: eras.get(n, '') for n in '012'})
    row['quality'] = inputs.get('quality', '')
    subtypes = [k[6:].capitalize() for k in sorted(inputs) if k.startswith('trait_') and inputs[k] is True]
    row['category_comment'] = ' + '.join([inputs.get('unit_category', '')] + subtypes).strip(' +')
    row['stat_pri_comment'] = row.get('pri_weapon', '') + ' + category/quality bonuses'
    row['stat_mental_comment'] = 'morale %s (%s)' % (row.get('morale', ''), row['quality'])
    return ','.join(str(row.get(h, '')).replace(',', ';') for h in SS64_HEADERS)


def ss64_export(result, packet, uid='', header=False):
    text = ','.join(SS64_HEADERS) if header else ss64_row(result, packet, uid)
    return {'name':'builder_ss64.csv','mime':'text/csv','text':text+'\n'}


# 131f: the original's two downloads, downloadRuntimeMetadata and downloadMercenaries.
_RUNTIME_SUBTYPES = ('bloc','raider','mounted','engineer','garrison')


def runtime_json(result, packet, uid=''):
    from . import builder_mercs
    inputs = contract.effective_inputs(packet)
    merc = inputs.get('trait_mercenary') is True
    weapons = {}
    for slot in ('pri','sec'):
        attrs = [t.strip() for t in str(inputs.get(slot+'_attr', '')).split(',') if t.strip()]
        native = set(result['native'].get(slot+'_attributes', []))
        weapons[slot] = {'category':inputs.get(slot+'_category', ''), 'twohand':inputs.get(slot+'_twohand') is True,
                         'custom_effects':[t for t in attrs if t not in native]}
    custom = result['metadata'].get('design_only', {}).get('unit_custom_attrs', [])
    raw = {'status':'design metadata; runtime implementation unspecified',
           'unit':uid or 'builder_preview',
           'campaign_movement_horse_flag':inputs.get('trait_mounted') is True,
           'engineer_flag':inputs.get('trait_engineer') is True,
           'garrison_flag':inputs.get('trait_garrison') is True,
           'automation':{'recruitment_mode':'mercenary_pool' if merc else 'faction',
                         'mercenary_pool_ids':builder_mercs.pools_of(inputs) if merc else [],
                         'runtime_tags':[t.capitalize() for t in _RUNTIME_SUBTYPES if inputs.get('trait_'+t) is True],
                         'implementation_target':'unspecified'},
           'weapons':weapons,
           'unit_custom_attributes':custom + result['metadata'].get('omitted', {}).get('attributes', [])}
    return {'name':'combat_reforged_runtime_design.json','mime':'application/json',
            'text':json.dumps(raw, ensure_ascii=True, indent=2)+'\n'}


def merc_snippets(packet, uid=''):
    from . import builder_mercs
    values, pools, errors = builder_mercs.settings(packet)
    if errors:
        text = '; EXPORT BLOCKED\n' + '\n'.join('; ' + e for e in errors)
    else:
        unit = uid or 'builder_preview'
        text = '; Merge each unit line into the named existing pool; preserve its regions.\n' + '\n\n'.join(
            'pool %s\n  unit %s exp %s cost %s replenish %s - %s max %s initial %s' % (
                p, unit, values['exp'], values['cost'], values['replenish'][0], values['replenish'][1],
                values['max'], values['initial']) for p in pools)
    return {'name':'descr_mercenaries_snippets.txt','mime':'text/plain','text':text+'\n'}
