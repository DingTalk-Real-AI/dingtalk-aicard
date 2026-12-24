"""Normalize legacy authoring formats into immutable effective action contracts."""
import copy

from . import VERSION, ContractError, canonical, digest, write
from .fields import validate_definitions, validate_value, field_checks, coverage, CONTROL_SHAPES
from .rules import validate_checks, paths, evaluate


def field_types(host):
    result = {}
    for name, f in host['fields'].items():
        kind = {'date': 'string', 'datetime': 'string', 'integer': 'number', 'choice[]': 'array'}.get(f['type'], f['type'])
        if kind == 'json':
            control = f.get('control') or host.get('authoringHints', {}).get('fields', {}).get(name, {}).get('component')
            kind = 'array' if CONTROL_SHAPES.get(control) in ('string-list', 'index-list') else 'object'
        result[host['fieldRoles'][name]] = kind
    return result


def names(value, host, label):
    if not isinstance(value, list) or any(not isinstance(n, str) or n not in host['fields'] for n in value) or len(value) != len(set(value)):
        raise ContractError(label + ' must name unique registered fields')
    return list(value)


def compile_action(host, ref, action, validate_fields, *, submit_fields=None, checks=None,
                   rule_version=1, controls=None):
    validate_definitions(host['fields'], host['fieldRoles'])
    if not isinstance(ref, str) or not ref or type(rule_version) is not int or rule_version < 1:
        raise ContractError('Action reference and positive rule version are required')
    if not isinstance(action, dict) or len(action) != 1 or not set(action) <= {'event', 'functionCall'}:
        raise ContractError('Action requires exactly one transport branch')
    action = copy.deepcopy(action)
    validate_fields = names(validate_fields, host, 'validateFields')
    if 'event' in action:
        event = action['event']
        if not isinstance(event, dict) or set(event) - {'name', 'context'} or not isinstance(event.get('name'), str) or not event['name']:
            raise ContractError('Event requires a registered name and context')
        context = event.setdefault('context', {})
        if not isinstance(context, dict): raise ContractError('Event context must be an object')
        if submit_fields is not None:
            submit_fields = names(submit_fields, host, 'submitFields')
            context['form'] = {name: {'path': host['fieldRoles'][name]} for name in submit_fields}
        else:
            form = context.get('form')
            root = form.get('path') if isinstance(form, dict) and set(form) == {'path'} else None
            # A registered field named "form" remains a flat callback argument.
            if isinstance(root, str) and root and root != host['fieldRoles'].get('form'):
                submit_fields = [n for n, p in host['fieldRoles'].items() if p.startswith(root.rstrip('/') + '/')]
                if not submit_fields and host['fields']:
                    raise ContractError('Legacy form root does not contain registered fields')
                context['form'] = {name: {'path': host['fieldRoles'][name]} for name in submit_fields}
            else:
                used = set(paths(list(context.values())))
                submit_fields = [n for n, p in host['fieldRoles'].items() if p in used]
        # Every form binding must fit the authorized submission projection.
        allowed = {host['fieldRoles'][n] for n in submit_fields}
        for path in paths(list(context.values())):
            if path in host['fieldRoles'].values() and path not in allowed:
                raise ContractError('Event context exposes an unsubmitted field')
            if path not in allowed and (path == '/' or path == '/form' or path.startswith('/form/')
                                        or any(p.startswith(path.rstrip('/') + '/')
                                               or path.startswith(p.rstrip('/') + '/')
                                               for p in host['fieldRoles'].values())):
                raise ContractError('Event binding overlaps a field outside the explicit submitted projection')
        if not set(validate_fields) <= set(submit_fields):
            raise ContractError('Validation needs current submitted values for its fields')
    else:
        if submit_fields:
            raise ContractError('Local actions cannot submit business fields')
        submit_fields = []
        function = action['functionCall']
        if not isinstance(function, dict) or not isinstance(function.get('call'), str) or not isinstance(function.get('args'), dict):
            raise ContractError('Invalid registered local capability')
    controls = copy.deepcopy(controls) if controls is not None else {
        n: f.get('control') or host.get('authoringHints', {}).get('fields', {}).get(n, {}).get('component')
        for n, f in host['fields'].items() if f['type'] == 'json'}
    from .fields import validate_control_shape
    for name in submit_fields:
        if host['fields'][name]['type'] == 'json':
            validate_control_shape(name, controls.get(name), host['fields'][name]['initial'])
    all_checks = field_checks(host, validate_fields) + copy.deepcopy(checks or [])
    read_scope = [host['fieldRoles'][n] for n in (submit_fields if 'event' in action else host['fields'])]
    validate_checks(all_checks, field_types(host), read_scope)
    effective = {'schema': VERSION, 'ref': ref, 'ruleVersion': rule_version,
                 'action': action, 'submitFields': submit_fields, 'validateFields': validate_fields,
                 'checks': all_checks, 'fields': copy.deepcopy(host['fields']),
                 'fieldRoles': copy.deepcopy(host['fieldRoles']), 'controls': controls,
                 'coverage': coverage(host['fields'], validate_fields)}
    effective['sha256'] = digest(effective)
    return effective


def registered(host, ref, recipe, *, dialect='dsl'):
    if dialect == 'dsl':
        required = {'action', 'validateFields'}
        allowed = required | {'checks', 'submitFields', 'ruleVersion', 'ruleRefs'}
        action = recipe.get('action') if isinstance(recipe, dict) else None
        validate = recipe.get('validateFields') if isinstance(recipe, dict) else None
    else:
        required = {'event'}; allowed = required | {'fields', 'checks', 'submitFields', 'ruleVersion', 'ruleRefs'}
        action = {'event': recipe.get('event')} if isinstance(recipe, dict) else None
        validate = recipe.get('fields', list(host['fields'])) if isinstance(recipe, dict) else None
    if not isinstance(recipe, dict) or set(recipe) - allowed or not required <= set(recipe):
        raise ContractError('Invalid registered action recipe')
    checks = copy.deepcopy(recipe.get('checks', []))
    if not isinstance(checks, list): raise ContractError('Action checks must be an array')
    refs = recipe.get('ruleRefs', [])
    if not isinstance(refs, list) or any(not isinstance(r, str) for r in refs) or len(set(refs)) != len(refs):
        raise ContractError('ruleRefs must be unique names')
    for rule_ref in refs:
        rule = host.get('rules', {}).get(rule_ref)
        if not isinstance(rule, dict) or set(rule) != {'condition', 'message'}:
            raise ContractError('Unknown registered rule: ' + rule_ref)
        checks.append(copy.deepcopy(rule))
    return compile_action(host, ref, action, validate, submit_fields=recipe.get('submitFields'),
                          checks=checks, rule_version=recipe.get('ruleVersion', 1))


def native(effective):
    verify(effective)
    return {key: copy.deepcopy(effective[key]) for key in ('action', 'checks')}


def verify(effective):
    if not isinstance(effective, dict) or effective.get('schema') != VERSION or effective.get('sha256') != digest({k: v for k, v in effective.items() if k != 'sha256'}):
        raise ContractError('Effective action contract identity mismatch')


def admit(effective, submitted, *, rule_version=None):
    """Validate authenticated current input before any business handler is invoked."""
    verify(effective)
    if rule_version is not None and (type(rule_version) is not int or rule_version != effective['ruleVersion']):
        raise ContractError('Stale action rule version')
    if not isinstance(submitted, dict) or set(submitted) != set(effective['submitFields']):
        raise ContractError('Submitted fields differ from authorized projection')
    model = {}; failures = []; normalized = {}
    for name, value in submitted.items():
        field = effective['fields'][name]
        try:
            from .wire import normalize
            normalized[name] = normalize(field, value) if name in effective['validateFields'] else copy.deepcopy(value)
            validate_value(name, field, normalized[name], submission=name in effective['validateFields'], control=effective['controls'].get(name))
        except ContractError as error:
            failures.append({'rule': 'field.' + name, 'message': str(error)})
        write(model, effective['fieldRoles'][name], copy.deepcopy(value))
    if not failures:
        for index, check in enumerate(effective['checks']):
            try:
                if evaluate(check['condition'], model) is not True:
                    failures.append({'rule': effective['ref'] + '.' + str(index), 'message': check['message']})
            except (ContractError, ValueError, TypeError, KeyError) as error:
                failures.append({'rule': effective['ref'] + '.' + str(index), 'message': 'Rule evaluation failed: ' + str(error)})
    if failures:
        raise ContractError('Submission violates the effective action contract', failures=failures)
    return normalized


def migrate(previous, replacement, *, expected_hash):
    """Host-owned migration primitive; caller authenticates and delivers atomically."""
    verify(previous); verify(replacement)
    if previous['sha256'] != expected_hash or previous['ref'] != replacement['ref'] or replacement['ruleVersion'] <= previous['ruleVersion']:
        raise ContractError('Invalid action contract migration')
    return copy.deepcopy(replacement)
