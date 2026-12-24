"""Enforce host-owned form controls and callback contracts."""
from a2ui_contracts.actions import admit, compile_action
from a2ui_contracts.fields import validate_definitions, validate_value
from a2ui_contracts.rules import paths

from .contracts import field_recipe
from .core import InputError, canonical, digest
from .data_patch import MISSING, overlaps, pointer, read

TYPES = {'string', 'integer', 'date', 'boolean', 'choice[]'}


def field_definition(definition, model, path):
    if (not isinstance(definition, dict) or 'initial' in definition
            or not isinstance(definition.get('type'), str) or definition['type'] not in TYPES):
        raise InputError('Expected a supported field definition without an initial value')
    value = read(model, pointer(path))
    if value is MISSING:
        raise InputError(f'Missing initial form value: {path}')
    result = {**definition, 'initial': value}
    validate_definitions({'field': result}, {'field': path})
    if result['type'] in {'integer', 'date', 'choice[]'}:
        initial_rules = {k: v for k, v in result.items() if k not in {'required', 'minItems'}}
        validate_value(path, initial_rules, value)
    return result


def validate_form_policy(form, action_grants):
    if (not isinstance(form, dict) or set(form) != {'fields', 'submissions'}
            or not isinstance(form['fields'], dict) or not 1 <= len(form['fields']) <= 128
            or not isinstance(form['submissions'], dict) or not 1 <= len(form['submissions']) <= 128):
        raise InputError('Expected host form fields and submission placements')
    field_paths = [pointer(path) for path in form['fields']]
    if any(overlaps(left, right) for i, left in enumerate(field_paths) for right in field_paths[i + 1:]):
        raise InputError('Host form field paths must be distinct and non-overlapping')
    covered = set()
    for cid, entry in form['submissions'].items():
        if (not cid or not isinstance(entry, dict) or set(entry) != {'action', 'bindings'}
                or not isinstance(entry['action'], str) or entry['action'] not in action_grants
                or not isinstance(entry['bindings'], dict) or not entry['bindings']
                or any(not isinstance(path, str) or path not in form['fields']
                       for path in entry['bindings'].values())
                or len(set(entry['bindings'].values())) != len(entry['bindings'])):
            raise InputError('Form submission must name a granted action and unique form fields')
        covered.update(entry['bindings'].values())
    if covered != set(form['fields']):
        raise InputError('Every host form field requires a submission placement')


def effective_submission(definitions, bindings, component_id, action):
    return compile_action({'fields': {name: definitions[path] for name, path in bindings.items()},
                           'fieldRoles': bindings}, component_id, action, list(bindings))


def fill_missing_submit_checks(nodes, model, policy):
    """Fill wholly omitted checks on exact trusted buttons before normal validation."""
    form = policy.get('form')
    if form is None:
        return {}
    changes = {}
    for node in nodes:
        action = node.get('action')
        component_id = node['id']
        submission = form['submissions'].get(component_id)
        if (submission is None or node['component'] != 'Button' or 'checks' in node
                or not isinstance(action, dict) or 'event' not in action
                or digest([component_id, ['action'], action]) != submission['action']):
            continue
        bindings = submission['bindings']
        definitions = {path: field_definition(form['fields'][path], model, path) for path in bindings.values()}
        checks = effective_submission(definitions, bindings, component_id, action)['checks']
        if checks:
            node['checks'] = checks
            changes[component_id] = checks
    return changes


def validate_form(form, model, placed):
    definitions = {path: field_definition(field, model, path) for path, field in form['fields'].items()}
    by_path = {}
    for node, templated in placed:
        value = node.get('value')
        if isinstance(value, dict) and isinstance(value.get('path'), str):
            by_path.setdefault(value['path'], []).append((node, templated))
    for path, field in definitions.items():
        recipe = field_recipe({'fields': {'field': field}, 'fieldRoles': {'field': path}}, 'field')
        candidates = by_path.get(path, [])
        if (len(candidates) != 1 or candidates[0][1]
                or candidates[0][0]['component'] != recipe['component']):
            raise InputError(f'Expected one matching static form control for {path}')
        node = candidates[0][0]
        if (node['component'] == 'NumberInput' and
                (node.get('precision', 0) != 0 or any(node.get(k) != recipe.get(k) for k in ('min', 'max')))
                or node['component'] == 'DateTimeInput' and
                (node.get('enableDate', True) is not True or node.get('enableTime', False) is not False)
                or node['component'] == 'ChoicePicker' and
                (node.get('variant') != recipe['variant'] or
                 sorted(item.get('value') for item in node.get('options', [])) !=
                 sorted(item['value'] for item in field['options']))):
            raise InputError(f'Form control differs from host constraints: {path}')
    nodes = {node['id']: node for node, templated in placed if not templated}
    contracts = {}
    for cid, submission in form['submissions'].items():
        node = nodes.get(cid, {})
        action = node.get('action')
        if (node.get('component') != 'Button' or not isinstance(action, dict)
                or digest([cid, ['action'], action]) != submission['action'] or 'event' not in action):
            raise InputError(f'Expected the registered static submission button: {cid}')
        bindings = submission['bindings']
        context = action['event'].get('context', {})
        if any(context.get(name) != {'path': path} for name, path in bindings.items()):
            raise InputError(f'Form event differs from the registered field projection: {cid}')
        if any(path not in bindings.values() and
               any(overlaps(pointer(path, root=True), pointer(field)) for field in definitions)
               for path in paths(list(context.values()))):
            raise InputError(f'Form event reads outside its registered fields: {cid}')
        effective = effective_submission(definitions, bindings, cid, action)
        checks = node.get('checks', [])
        authored = {canonical(check['condition']) for check in checks}
        required = {canonical(check['condition']) for check in effective['checks']}
        if not required <= authored:
            problem = 'omits' if not checks else 'has conditions that differ from'
            raise InputError(f'Submission button {problem} the required host checks: {cid}. '
                             'Use the exact action recipe conditions and preserve JSON escaping.')
        if authored != required or len(checks) != len(authored):
            raise InputError(f'Submission button has unregistered or duplicate checks: {cid}')
        contracts[cid] = effective
    return contracts


def admit_form_submission(native, policy, component_id, submitted):
    """Check values after the business host authenticates and deduplicates the callback."""
    from .update_validation import validate_graph, validate_policy
    validate_policy(policy)
    contracts = validate_graph(native, policy) or {}
    if not isinstance(component_id, str) or component_id not in contracts:
        raise InputError('Form submission is not granted by the current host')
    return admit(contracts[component_id], submitted)
