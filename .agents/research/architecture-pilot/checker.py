"""Controller-only cases and expected answers. Never import model code here."""
from copy import deepcopy
import json

BASE = {'enabled': True, 'retries': 3, 'label': 'default',
        'endpoint': 'https://default.invalid', 'token': None}


def cases(stage):
    result = []

    def add(name, document, values=None, *, profile='default', overrides=None,
            operation='call', module='resolver', function='resolve', error=False,
            origins=None, command=None, explain=False, repeat=False):
        request = {'operation': operation, 'document': deepcopy(document),
                   'profile': profile, 'overrides': deepcopy(overrides or {}),
                   'module': module, 'function': function}
        if command:
            request['command'] = command
        if explain:
            request['explain'] = True
        if repeat:
            request['repeat'] = True
        result.append({'name': name, 'request': request, 'expected': deepcopy(values),
                       'error': error, 'origins': deepcopy(origins), 'repeat': repeat})

    basic = {'profiles': {'default': {}}}
    add('builtins', basic, BASE)
    vals = {**BASE, 'enabled': False, 'retries': 0, 'label': '', 'endpoint': '', 'token': ''}
    add('all_falsy_values', {'profiles': {'default': {k: vals[k] for k in vals}}}, vals)
    chain = {'defaults': {'label': 'root', 'retries': 8, 'token': 'secret'}, 'profiles': {
        'grand': {'enabled': False, 'retries': 6},
        'parent': {'extends': 'grand', 'label': ''},
        'default': {'extends': 'parent', 'retries': 0}}}
    combined = {**BASE, 'enabled': False, 'retries': 0, 'label': '', 'token': 'secret'}
    add('ancestor_chain', chain, combined)
    overridden = {**combined, 'enabled': True, 'retries': 2, 'endpoint': 'local'}
    add('override_wins', chain, overridden, overrides={'enabled': True, 'retries': 2, 'endpoint': 'local'})
    add('override_falsy_wins', {'profiles': {'default': {'label': 'profile', 'retries': 9, 'enabled': True}}},
        {**BASE, 'enabled': False, 'retries': 0, 'label': ''}, overrides={'enabled': False, 'retries': 0, 'label': ''})
    add('unknown_selected', basic, error=True, profile='missing')
    add('missing_parent', {'profiles': {'default': {'extends': 'missing'}}}, error=True)
    add('direct_cycle', {'profiles': {'default': {'extends': 'default'}}}, error=True)
    cycle = {'profiles': {'default': {'extends': 'other'}, 'other': {'extends': 'default'}}}
    add('indirect_cycle_despite_override', cycle, error=True, overrides=BASE)
    add('unrelated_cycle_ignored', {'profiles': {'default': {}, 'other': {'extends': 'other'}}}, BASE)
    for field, value in [('enabled', 0), ('retries', True), ('retries', -1), ('label', []), ('endpoint', 8), ('token', {})]:
        add('bad_type_' + field + '_' + type(value).__name__, {'profiles': {'default': {field: value}}}, error=True)
    for layer in ('defaults', 'profile', 'override'):
        doc = deepcopy(basic)
        kwargs = {}
        if layer == 'defaults':
            doc['defaults'] = {'typo': 'x'}
        elif layer == 'profile':
            doc['profiles']['default'] = {'typo': 'x'}
        else:
            kwargs['overrides'] = {'typo': 'x'}
        add('unknown_field_' + layer, doc, error=True, **kwargs)
    add('invalid_ancestor_not_masked', {'profiles': {'parent': {'retries': -1}, 'default': {'extends': 'parent', 'retries': 1}}}, error=True)
    add('defaults_metadata_forbidden', {'defaults': {'extends': 'parent'}, **basic}, error=True)
    add('overrides_metadata_forbidden', basic, error=True, overrides={'extends': 'parent'})
    add('inputs_and_defaults_immutable', chain, combined, repeat=True)
    optional_null = {'defaults': {'endpoint': 'inherited', 'token': 'old'}, 'profiles': {'default': {'endpoint': None, 'token': None}}}
    add('optional_null_semantics', optional_null,
        {**BASE, 'endpoint': None, 'token': None} if stage == 3 else {**BASE, 'endpoint': 'inherited', 'token': 'old'})
    for field in ('enabled', 'retries', 'label'):
        add('required_null_' + field, {'profiles': {'default': {field: None}}}, BASE if stage < 3 else None, error=stage == 3)
    add('inspect_cycle_without_resolution', cycle, {'default_keys': [], 'profiles': ['default', 'other']},
        operation='inspect', module='inspector', function='inspect_document')
    add('export_exact', chain,
        json.dumps({'profile': 'default', 'values': {**combined, 'token': '<redacted>'} if stage == 3 else combined}, sort_keys=True, separators=(',', ':')),
        module='exporter', function='export_document')
    add('cli_resolve_actual_values', chain, combined, operation='cli', command='resolve')
    add('cli_inspect', cycle, {'default_keys': [], 'profiles': ['default', 'other']}, operation='cli', command='inspect')
    add('cli_export', chain, {'profile': 'default', 'values': {**combined, 'token': '<redacted>'} if stage == 3 else combined}, operation='cli', command='export')
    add('cli_reject_bad_value', {'profiles': {'default': {'retries': -1}}}, error=True, operation='cli', command='resolve')
    for i, doc in enumerate([[], {'extra': 1}, {'defaults': []}, {'profiles': []}, {'profiles': {'default': 1}}, {'profiles': {'default': {'extends': ''}}}]):
        add('load_invalid_structure_' + str(i), doc, operation='load', error=True)
    add('load_does_not_resolve_cycles', cycle, cycle, operation='load')
    if stage >= 2:
        origins = {'enabled': 'profile:grand', 'retries': 'profile:default', 'label': 'profile:parent', 'endpoint': 'builtin', 'token': 'defaults'}
        add('api_origins', chain, {'values': combined, 'origins': origins}, function='resolve_with_origins')
        add('cli_explain', chain, {'values': {**combined, 'token': '<redacted>'} if stage == 3 else combined, 'origins': origins}, operation='cli', command='resolve', explain=True)
        add('builtin_origins', basic, {'values': BASE, 'origins': {k: 'builtin' for k in BASE}}, function='resolve_with_origins')
        add('override_origins', chain, {'values': {**combined, 'label': ''}, 'origins': {**origins, 'label': 'override'}}, overrides={'label': ''}, function='resolve_with_origins')
        null_origins = {k: 'builtin' for k in BASE}
        null_origins.update({'endpoint': 'profile:default' if stage == 3 else 'defaults', 'token': 'profile:default' if stage == 3 else 'defaults'})
        null_values = {**BASE, 'endpoint': None, 'token': None} if stage == 3 else {**BASE, 'endpoint': 'inherited', 'token': 'old'}
        add('null_origins', optional_null, {'values': null_values, 'origins': null_origins}, function='resolve_with_origins')
        for command in ('inspect', 'export'):
            add('explain_resolve_only_' + command, basic, operation='cli', command=command, explain=True, error=True)
    if stage == 3:
        for token in ('', 'sensitive-token'):
            doc = {'profiles': {'default': {'token': token}}}
            values = {**BASE, 'token': token}
            origins = {k: 'builtin' for k in BASE};origins['token'] = 'profile:default'
            add('api_no_redaction_' + repr(token), doc, {'values': values, 'origins': origins}, function='resolve_with_origins')
            add('explain_redaction_' + repr(token), doc, {'values': {**values, 'token': '<redacted>'}, 'origins': origins}, operation='cli', command='resolve', explain=True)
            add('export_redaction_' + repr(token), doc, json.dumps({'profile': 'default', 'values': {**values, 'token': '<redacted>'}}, sort_keys=True, separators=(',', ':')), module='exporter', function='export_document')
        add('overridden_invalid_null', {'profiles': {'parent': {'enabled': None}, 'default': {'extends': 'parent'}}}, error=True, overrides={'enabled': True})
        add('override_clears_optional', chain, {**combined, 'token': None}, overrides={'token': None})
    return result


def evaluate(case, observed):
    """Compare only JSON-compatible observations; model code never runs here."""
    if not isinstance(observed, dict):
        return False
    request = case['request']
    if case['error']:
        if request['operation'] == 'cli':
            r = observed.get('result', {})
            return observed.get('ok') is True and r.get('code') == 2 and bool(r.get('stderr')) and not r.get('stdout')
        return observed.get('ok') is False and observed.get('error') in {'ValueError', 'TypeError', 'KeyError'}
    if observed.get('ok') is not True:
        return False
    r = observed.get('result', {})
    if request['operation'] == 'cli':
        if r.get('code') != 0 or r.get('stderr') or len(r.get('stdout', '').splitlines()) != 1:
            return False
        try:
            actual = json.loads(r['stdout'])
        except (ValueError, TypeError):
            return False
    else:
        actual = r.get('value')
        if request['operation'] not in {'load', 'readiness'} and r.get('inputs_unchanged') is not True:
            return False
    if json.dumps(actual, sort_keys=True) != json.dumps(case['expected'], sort_keys=True):
        return False
    return not case['repeat'] or json.dumps(r.get('second_value'), sort_keys=True) == json.dumps(BASE, sort_keys=True)
