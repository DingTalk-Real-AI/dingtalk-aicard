"""Validate the sole authoring envelope and project host-controlled recipes."""
import copy
import re

from a2ui_contracts.fields import finite, validate_definitions, validate_value

from .core import InputError
from .limits import _check_json_limits
from . import ROUTE

FIELD = re.compile(r'[A-Za-z][A-Za-z0-9_]{0,50}')
IDENTITY = re.compile(r'[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}')
TYPES = {'string', 'integer', 'date', 'boolean', 'choice[]'}
RULES = {'required', 'minimum', 'maximum', 'minItems', 'maxItems'}
FIELDS = {'type', 'label', 'initial', 'options'} | RULES
MAX_FIELDS = 20
LOCAL_HOST = {'surfaceId': 'local-' + ROUTE + '-card', 'interactive': False}


def field_map(value, name):
    if not isinstance(value, dict) or len(value) > MAX_FIELDS or any(
            not FIELD.fullmatch(key) or key in {'constructor', 'prototype'} for key in value):
        raise InputError(f'{name} must contain at most {MAX_FIELDS} valid field names')
    return value


def literal(value):
    if isinstance(value, list):
        return all(literal(child) for child in value)
    if isinstance(value, dict):
        return not set(value) & {'path', 'call', '__proto__', 'constructor', 'prototype'} and all(
            literal(child) for child in value.values())
    return True


def validate_host(host):
    if not isinstance(host, dict) or set(host) - {
            'surfaceId', 'interactive', 'eventName', 'context', 'formRoot', 'fieldRules', 'currentValues'}:
        raise InputError('Expected a host with surfaceId, interactive and only documented optional keys')
    _check_json_limits(host)
    surface = host.get('surfaceId')
    if not isinstance(surface, str) or not IDENTITY.fullmatch(surface) or type(host.get('interactive')) is not bool:
        raise InputError('Host requires a valid surfaceId and boolean interactive')
    if host.get('formRoot', '/form') != '/form':
        raise InputError('The permitted form root is /form')
    rules = field_map(host.get('fieldRules', {}), 'host.fieldRules')
    current = field_map(host.get('currentValues', {}), 'host.currentValues')
    if host['interactive']:
        event = host.get('eventName')
        if not isinstance(event, str) or not IDENTITY.fullmatch(event) or event == 'reply.continue':
            raise InputError('Interactive host requires an actual business event name')
        if current:
            raise InputError('Use currentValues with a fresh display-only continuation host')
    elif rules or 'eventName' in host or 'context' in host:
        raise InputError('Display-only hosts cannot authorize submission or editable field rules')
    context = host.get('context', {})
    if not isinstance(context, dict) or not literal(context) or not literal(current):
        raise InputError('Host context and current values must contain literal data')
    for name, rule in rules.items():
        if not isinstance(rule, dict) or not rule or set(rule) - RULES:
            raise InputError('Unsupported host field rules for ' + name)
        if ('required' in rule and type(rule['required']) is not bool
                or any(key in rule and not finite(rule[key]) for key in ('minimum', 'maximum'))
                or any(key in rule and (type(rule[key]) is not int or not 0 <= rule[key] <= 1000)
                       for key in ('minItems', 'maxItems'))):
            raise InputError('Invalid host constraint value for ' + name)
        for low, high in (('minimum', 'maximum'), ('minItems', 'maxItems')):
            if low in rule and high in rule and rule[low] > rule[high]:
                raise InputError('Host minimum exceeds maximum for ' + name)
    return host


def authoring_host(source, host):
    if not isinstance(source, dict) or not {'fields', 'document'} <= set(source) or set(source) - {
            'fields', 'hints', 'document'}:
        raise InputError('Expected the fields, optional hints and document envelope')
    fields = copy.deepcopy(field_map(source['fields'], 'fields'))
    hints = field_map(source.get('hints', {}), 'hints')
    if fields and not host['interactive']:
        raise InputError('An interactive host with an authorized event is required for editable fields')
    context = host.get('context', {})
    if set(fields) & set(context):
        raise InputError('Editable fields cannot replace fixed host event context')
    rules = host.get('fieldRules', {})
    if set(rules) - set(fields):
        raise InputError('Missing host-required field declarations: ' + ', '.join(sorted(set(rules) - set(fields))))
    for name, field in fields.items():
        if not isinstance(field, dict) or set(field) - FIELDS or not isinstance(field.get('type'), str) or field['type'] not in TYPES:
            raise InputError('Invalid field declaration: ' + name)
        for key, value in rules.get(name, {}).items():
            if key in field and (type(field[key]) is not type(value) or field[key] != value):
                raise InputError('Field rule differs from the trusted host: ' + name + '.' + key)
            field[key] = value
    paths = {name: '/form/' + name for name in fields}
    validate_definitions(fields, paths)
    for name, field in fields.items():
        if field['type'] == 'choice[]' and field.get('minItems', 0) > len(field['options']):
            raise InputError(name + ': minimum selection count exceeds the available options')
        if field['type'] == 'choice[]' and field.get('required') and field.get('maxItems') == 0:
            raise InputError(name + ': required choice cannot have a maximum of zero selections')
        # Empty drafts remain authorable. Any present choice/date and integer
        # initial still have to fit the control's domain and upper bounds.
        initial_rules = {k: v for k, v in field.items() if k not in ('required', 'minItems')}
        validate_value(name, initial_rules, field['initial'])
    for name, hint in hints.items():
        if name not in fields or fields[name]['type'] != 'string' or not isinstance(hint, dict) or set(hint) != {
                'multiline'} or type(hint['multiline']) is not bool:
            raise InputError('Invalid multiline hint for ' + name)
    hints = {**hints}
    for name, field in fields.items():
        if field['type'] == 'string' and '\n' in field['initial']:
            if hints.get(name, {}).get('multiline') is False:
                raise InputError('Text with line breaks requires a multiline hint: ' + name)
            hints[name] = {'multiline': True}
    event = None
    if host['interactive']:
        event = {'name': host['eventName'],
                 'context': {**context, **{name: {'path': path} for name, path in paths.items()}}}
    surface = host['surfaceId']
    return {'surfaceId': surface, 'requestId': surface, 'replyId': surface, 'revision': 1, 'fields': fields,
            'fieldRoles': paths,
            'initialData': {'data': host.get('currentValues', {}), 'view': {}, 'ui': {},
                            'form': {name: field['initial'] for name, field in fields.items()}},
            'event': event, 'actionRegistry': {'reply.continue': {'kind': 'conversation', 'effect': 'draft-only'}} if event else {},
            'interactionPolicy': 'conversation', 'authoringHints': {'fields': hints},
            'runtimeProfile': 'date-binding-20261031'}


DECLARATION = 'aicard-authoring-declaration/v1'
GRANT = 'aicard-authoring-grant/v1'


def unsafe_keys(value):
    if isinstance(value, list):
        return any(unsafe_keys(child) for child in value)
    if isinstance(value, dict):
        return bool(set(value) & {'__proto__', 'constructor', 'prototype'}) or any(
            unsafe_keys(child) for child in value.values())
    return False


def prepare_authoring(declaration, grant):
    """Project independent application grants without deriving business authority."""
    from .capability import authoring_context
    from .data_patch import MISSING, overlaps, pointer, prefix, read
    from .identity import Identity
    from .state import validate_target
    from .update_validation import action_grant, protocol, validate_policy, validate_row_controls
    optional = {'submit', 'submissions', 'fieldContracts', 'actions', 'controls', 'bindings',
                'resources', 'attachments', 'catalogs', 'rowControls', 'httpResources', 'hostResultText'}
    if not isinstance(grant, dict) or grant.get('schema') != GRANT or set(grant) - optional != {
            'schema', 'sessionRef', 'target', 'create'}:
        raise InputError('Expected an ' + GRANT + ' grant with sessionRef, target, create and scoped permissions')
    _check_json_limits(grant)
    create, target = grant['create'], grant['target']
    if (not isinstance(grant['sessionRef'], str) or not IDENTITY.fullmatch(grant['sessionRef'])
            or not isinstance(create, dict) or set(create) != {'surfaceId', 'catalogId'}
            or not isinstance(create['catalogId'], str) or not create['catalogId'].startswith('https://')):
        raise InputError('Grant requires a session reference and surfaceId/catalogId creation')
    validate_target(target, allow_pending=True)
    if target['surfaceId'] != create['surfaceId']:
        raise InputError('Grant target must match the created surface')

    def granted_list(name):
        values = grant.get(name, [])
        if not isinstance(values, list) or len(values) > 128:
            raise InputError('Grant ' + name + ' requires at most 128 entries')
        return copy.deepcopy(values)

    if 'submit' in grant and 'submissions' in grant:
        raise InputError('Use either submit or submissions, not both')
    submits = [grant['submit']] if 'submit' in grant else granted_list('submissions')
    hosts = []
    for submit in submits:
        allowed = {'context'} | ({'fields'} if 'submissions' in grant else set())
        if not isinstance(submit, dict) or set(submit) - allowed != {'key', 'eventName'}:
            raise InputError('Submit grant requires key, eventName and optional context/fields')
        host = {'surfaceId': create['surfaceId'], 'interactive': True,
                'eventName': submit['eventName'], 'context': submit.get('context', {})}
        validate_host(host)
        hosts.append(host)
    host = hosts[0] if hosts else {'surfaceId': create['surfaceId'], 'interactive': False}
    validate_host(host)
    if not isinstance(declaration, dict) or declaration.get('schema') != DECLARATION or set(declaration) - {
            'data'} != {'schema', 'fields'}:
        raise InputError('Expected an ' + DECLARATION + ' declaration with fields and optional data')
    _check_json_limits(declaration)
    data = declaration.get('data')
    if data is not None and (not isinstance(data, dict) or unsafe_keys(data)):
        raise InputError('Declaration data must be a plain object without prototype keys')
    source_fields = declaration['fields']
    if 'fieldContracts' in grant:
        trusted_fields = field_map(grant['fieldContracts'], 'grant.fieldContracts')
        source_fields = field_map(source_fields, 'fields')
        if set(trusted_fields) != set(source_fields):
            raise InputError('Declared fields differ from the trusted field registry')
        for name, contract in trusted_fields.items():
            if (not isinstance(contract, dict) or 'initial' in contract or
                    not isinstance(source_fields[name], dict) or 'initial' not in source_fields[name]
                    or any(key != 'initial' and (key not in contract or source_fields[name][key] != contract[key])
                           for key in source_fields[name])):
                raise InputError('Field declaration differs from the trusted contract: ' + name)
        source_fields = {name: {**contract, 'initial': source_fields[name]['initial']}
                         for name, contract in trusted_fields.items()}
    declared = authoring_host({'fields': source_fields, 'document': None}, host)
    fields, paths = declared['fields'], declared['fieldRoles']
    if any(set(fields) & set(item.get('context', {})) for item in hosts):
        raise InputError('Editable fields cannot replace fixed host event context')
    model = {'form': declared['initialData']['form']}
    owners = {path: 'user' for path in paths.values()}
    readable = list(paths.values())
    if data is not None:
        model['data'] = copy.deepcopy(data)
        owners['/data'] = 'server'
    for entry in granted_list('bindings'):
        if (not isinstance(entry, dict) or set(entry) - {'initial', 'readable', 'readablePaths'} != {'path', 'owner'}
                or entry['owner'] not in ('server', 'user', 'host')
                or type(entry.get('readable', False)) is not bool):
            raise InputError('Binding grant requires path, owner and optional initial/readable')
        parts = pointer(entry['path'])
        read_paths = entry.get('readablePaths', [])
        if (not isinstance(read_paths, list) or len(read_paths) > 128
                or any(not prefix(parts, pointer(path)) for path in read_paths)
                or len(set(read_paths)) != len(read_paths)):
            raise InputError('Binding read paths must be distinct bounded paths within the owned subtree')
        if (overlaps(parts, ('card', 'flowStatus'))
                or any(overlaps(parts, pointer(path)) for path in owners)):
            raise InputError('Binding grants cannot overlap declared data, fields or transport state')
        if 'initial' not in entry and entry['owner'] != 'host':
            raise InputError('Non-host bindings require an explicit initial value')
        if 'initial' in entry:
            if not literal(entry['initial']) or unsafe_keys(entry['initial']):
                raise InputError('Binding initials must contain literal data without prototype keys')
            node = model
            for part in parts[:-1]:
                node = node.setdefault(part, {})
                if not isinstance(node, dict):
                    raise InputError('Binding initials require plain object parents')
            if parts[-1] in node:
                raise InputError('Binding initials cannot replace declared data')
            node[parts[-1]] = copy.deepcopy(entry['initial'])
        owners[entry['path']] = entry['owner']
        if entry.get('readable', False):
            readable.append(entry['path'])
        readable.extend(read_paths)
    actions, exact, submissions = [], [], {}
    placements = {}

    def placement(entry, action):
        required = {'key', 'component', 'propertyPath', 'value'} if action else {'key', 'component'}
        if (not isinstance(entry, dict) or set(entry) - {'root'} != required
                or type(entry.get('root', False)) is not bool
                or not isinstance(entry['component'], str)):
            raise InputError('Invalid trusted placement')
        key, component, root = entry['key'], entry['component'], entry.get('root', False)
        cid = Identity({}).allocate(key, component, root=root)
        previous = placements.get(key)
        if previous is not None and previous != (component, root):
            raise InputError('Conflicting trusted placement identity: ' + key)
        if root and any(name != key and value[1] for name, value in placements.items()):
            raise InputError('Only one trusted root placement is permitted')
        placements[key] = (component, root)
        return cid

    for submit in submits:
        names = submit.get('fields', list(paths))
        if (not isinstance(names, list) or not all(isinstance(name, str) and name in paths for name in names)
                or len(set(names)) != len(names)):
            raise InputError('Submission fields must be distinct declared field names')
        bindings = {name: paths[name] for name in names}
        value = {'event': {'name': submit['eventName'], 'context': {
            **copy.deepcopy(submit.get('context', {})),
            **{name: {'path': path} for name, path in bindings.items()}}}}
        entry = {'key': submit['key'], 'component': 'Button', 'propertyPath': ['action'], 'value': value}
        cid = placement(entry, True)
        if any(item['key'] == submit['key'] for item in actions):
            raise InputError('Duplicate submission key: ' + submit['key'])
        actions.append(entry)
        exact.append(action_grant(cid, ['action'], value))
        if bindings:
            submissions[cid] = {'action': exact[-1], 'bindings': bindings}
    for entry in granted_list('actions'):
        cid = placement(entry, True)
        location = entry['propertyPath']
        if (not isinstance(location, list) or not location
                or not all(isinstance(part, str) or type(part) is int and part >= 0 for part in location)
                or not isinstance(entry['value'], dict)):
            raise InputError('Action grants require an exact property path and action object')
        if set(entry['value']) == {'functionCall'} and isinstance(entry['value']['functionCall'], dict):
            # Accept the native Button.action shape and grant its canonical function-call placement.
            entry = {**entry, 'propertyPath': [*location, 'functionCall'], 'value': entry['value']['functionCall']}
            location = entry['propertyPath']
        value = entry['value']
        event = value.get('event')
        if 'event' in value:
            if (not isinstance(event, dict) or not isinstance(event.get('name'), str)
                    or not IDENTITY.fullmatch(event['name'])):
                raise InputError('Action grants require a named event')
        elif not isinstance(value.get('call'), str) or not protocol().is_action_function(value['call']):
            raise InputError('Action grants require an event or effect function')
        if any(item['key'] == entry['key'] and item['propertyPath'] == location for item in actions):
            raise InputError('Duplicate action placement')
        actions.append(entry)
        exact.append(action_grant(cid, location, entry['value']))
    controls = granted_list('controls')
    control_ids = [placement(entry, False) for entry in controls]
    if len(set(control_ids)) != len(control_ids):
        raise InputError('Duplicate host control placement')
    catalogs = granted_list('catalogs')
    if not all(isinstance(item, str) for item in catalogs):
        raise InputError('Catalog grants must contain strings')
    # An exact openUrl grant already approves its literal destination as a resource.
    opened = [entry['value']['args']['url'] for entry in actions
              if entry['value'].get('call') == 'openUrl' and isinstance(entry['value'].get('args'), dict)
              and isinstance(entry['value']['args'].get('url'), str)
              and entry['value']['args']['url'].startswith('https://')]
    policy = {'schema': 'aicard-update-policy/v1', 'paths': owners, 'actions': exact,
              'resources': list(dict.fromkeys([*granted_list('resources'), *opened])), 'allowWholeModel': False,
              'catalogs': list(dict.fromkeys([create['catalogId'], *catalogs]))}
    display_selections = {}
    for name, required in (('httpResources', {'key', 'component', 'propertyPath', 'url'}),
                           ('hostResultText', {'key', 'component', 'path', 'action'})):
        entries = granted_list(name)
        converted = []
        for entry in entries:
            optional = {'root', 'values'} if name == 'hostResultText' else {'root'}
            if not isinstance(entry, dict) or set(entry) - optional != required:
                raise InputError('Invalid trusted ' + name + ' placement')
            cid = placement({key: entry[key] for key in ('key', 'component', 'root') if key in entry}, False)
            if name == 'hostResultText' and (entry['component'] != 'Text' or entry['path'] not in readable):
                raise InputError('Host-result Text requires a Text consumer and explicit model read permission')
            converted.append({'id': cid, **{key: copy.deepcopy(value) for key, value in entry.items()
                                           if key not in ('key', 'component', 'root')}})
        if entries:
            display_selections[name] = entries
            policy[name] = converted
    if controls:
        policy['interactiveControls'] = control_ids
    row_controls = granted_list('rowControls')
    row_grants = []
    for entry in row_controls:
        if (not isinstance(entry, dict) or set(entry) != {
                'key', 'component', 'sourcePath', 'identityPath', 'identities', 'valuePath'}
                or entry['component'] not in {'TextField', 'CheckBox', 'Switch', 'NumberInput', 'ChoicePicker', 'DateTimeInput'}):
            raise InputError('Row authoring grants require an exact editable placement and stable identities')
        cid = placement({'key': entry['key'], 'component': entry['component']}, False)
        row_grant = {name: copy.deepcopy(entry[name]) for name in ('sourcePath', 'identityPath', 'identities')}
        row_grant['id'] = cid
        validate_row_controls([row_grant])
        source = pointer(entry['sourcePath'])
        rows = read(model, source)
        identity = pointer('/' + entry['identityPath'])
        if not isinstance(entry['valuePath'], str) or entry['valuePath'].startswith('/'):
            raise InputError('Row valuePath must be relative to its item')
        value_path = pointer('/' + entry['valuePath'])
        if (not isinstance(rows, list) or [read(row, identity) for row in rows] != entry['identities']
                or overlaps(identity, value_path)):
            raise InputError('Row authoring data must retain distinct stable identities and editable leaves')
        for i, row in enumerate(rows):
            value_parts = source + (str(i),) + value_path
            path = '/' + '/'.join(part.replace('~', '~0').replace('/', '~1') for part in value_parts)
            if (read(row, value_path) is MISSING or any(
                    overlaps(value_parts, pointer(existing)) and owner != 'server'
                    for existing, owner in owners.items())):
                raise InputError('Row value is absent or overlaps a separately protected binding')
            owners[path] = 'user'
            for readable_path in (path, '/' + '/'.join(part.replace('~', '~0').replace('/', '~1')
                                                      for part in source + (str(i),) + identity)):
                if readable_path not in readable:
                    readable.append(readable_path)
        row_grants.append(row_grant)
    if row_grants:
        policy['rowControls'] = row_grants
    attachments = granted_list('attachments')
    if attachments:
        policy['attachments'] = attachments
    descriptor = {'sessionRef': grant['sessionRef'], 'target': copy.deepcopy(target),
                  'create': copy.deepcopy(create), 'dataModel': model,
                  'modelReadablePaths': readable, 'policy': policy}
    if fields:
        descriptor['fieldSemantics'] = {paths[name]: {k: v for k, v in field.items() if k != 'initial'}
                                        for name, field in fields.items()}
        policy['form'] = {'fields': copy.deepcopy(descriptor['fieldSemantics']), 'submissions': submissions}
    selection = {'bindings': readable, 'actions': actions, **display_selections}
    for name, values in (('controls', controls), ('rowControls', row_controls), ('resources', policy['resources']), ('attachments', attachments)):
        if values:
            selection[name] = copy.deepcopy(values)
    validate_policy(policy)
    authoring_context(descriptor, selection)
    return descriptor, selection
