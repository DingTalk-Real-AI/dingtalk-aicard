"""Validate native messages, materialized graphs, bindings and current host grants."""
from html import unescape
import math
import re

from .resources import component_slots
from .core import InputError, canonical, digest
from .data_patch import FORBIDDEN, MISSING, overlaps, pointer, prefix, read
from .display_policy import (http_granted, infer_result_text, resource_url,
                             result_text_grant, validate_display_policy)
from .form_contract import validate_form, validate_form_policy
from .limits import MAX_COMPONENT_DEPTH, _check_json_limits
from .resources import protocol, validator
from .transitions import validate_transitions

MAX_RETAINED = 512
MAX_EXPANDED = 2000
MAX_DEPTH = MAX_COMPONENT_DEPTH
MAX_WIRE = 64 * 1024
MAX_STATE = 512 * 1024
WRITABLE_CONTROLS = {
    'TextField', 'ChoicePicker', 'CheckBox', 'Switch', 'DateTimeInput', 'NumberInput',
    'Rating', 'InputList', 'CheckboxListMulti', 'CheckableImageList',
    'UserPicker', 'ConversationPicker', 'ImageUpload',
}
HOST_CONTROLS = {'UserPicker', 'ConversationPicker', 'ImageUpload'}
# The renderer treats these Unicode punctuation characters as link separators.
URL = re.compile(r"""(?:[a-z][a-z0-9+.-]*://|(?<![\w:])(?:javascript|data|file|vbscript|dingtalk):)[^\s<>"'\[\]`，。；«»]+""", re.I)
MARKDOWN_DESTINATION = re.compile(r'\]\s*\(\s*|^[ \t>]*\[[^\]]+\]:\s*', re.M)
MARKDOWN_URL = re.compile(r'<([^\s<>\\]+)>|([^\s()<>\\]+)(?=\s|\)|$)')
MARKDOWN_HTML = re.compile(r'<\s*(?:[a-z][\w-]*(?=[\s/>])|!--)', re.I)
UNQUALIFIED_LINK = re.compile(r'(?<![\w:/])(?:www\.|(?:ftp|mailto|tel):)|<\s*[^<>\s]+@[^<>\s]+>', re.I)
TEXT_INTERPOLATION = re.compile(r'\$\{(/?[A-Za-z0-9_-]+(?:/[A-Za-z0-9_-]+)*)\}')
MARKDOWN_MENTION = re.compile(r'<a\s+atId="(?:[A-Za-z0-9_=-]+|\$\{/[A-Za-z0-9_/~.-]+\})"\s*>')
ATTACHMENT = re.compile(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,127}\Z')
URL_FIELDS = {'url', 'darkUrl', 'imageUrl', 'posterUrl', 'coverUrl', 'fileUrl', 'audioUrl', 'videoUrl',
              'previewUrl', 'linkUrl'}
# Only these arguments can copy arbitrary strings into rendered Text.
TEXT_OUTPUT_ARGS = {'formatCurrency': ('currency',), 'formatDate': ('format',),
                    'pluralize': ('zero', 'one', 'two', 'few', 'many', 'other'),
                    'objectGet': ('value',), 'arrayGet': ('value',)}


class WireBudgetError(InputError):
    def __init__(self, message, budget):
        super().__init__(message)
        self.budget = budget


def is_writable_control(node):
    """Follow native writeback semantics rather than the component category."""
    kind = node.get('component')
    if kind not in WRITABLE_CONTROLS:
        return False
    # Slider is always read-only. Rating only writes when its event handler exists.
    handler = node.get('onTap')
    return kind != 'Rating' or isinstance(handler, dict) and isinstance(handler.get('event'), dict)


def validate_row_controls(grants):
    if not isinstance(grants, list) or len(grants) > 128:
        raise InputError('Expected at most 128 row control grants')
    seen = set()
    for grant in grants:
        if not isinstance(grant, dict) or set(grant) != {'id', 'sourcePath', 'identityPath', 'identities'}:
            raise InputError('Row controls require an exact component, source and stable row identities')
        cid = grant['id']
        source = pointer(grant['sourcePath'])
        identity = pointer('/' + grant['identityPath']) if isinstance(grant['identityPath'], str) else ()
        identities = grant['identities']
        if (not isinstance(cid, str) or not cid or not identity or grant['identityPath'].startswith('/')
                or (cid, source) in seen or not isinstance(identities, list) or len(identities) > MAX_EXPANDED
                or any(not isinstance(value, str) or not value or len(value) > 128 for value in identities)
                or len(set(identities)) != len(identities)):
            raise InputError('Invalid, duplicate or unbounded row control identities')
        seen.add((cid, source))


def validate_policy(policy):
    required = {'schema', 'paths', 'actions', 'resources', 'allowWholeModel', 'catalogs'}
    if not isinstance(policy, dict) or set(policy) - {'allowDelete', 'attachments', 'interactiveControls', 'form', 'rowControls', 'transitions', 'httpResources', 'hostResultText'} != required:
        raise InputError('Expected a complete host lifecycle policy')
    if (policy['schema'] != 'aicard-update-policy/v1' or type(policy['allowWholeModel']) is not bool
            or type(policy.get('allowDelete', False)) is not bool):
        raise InputError('Invalid host lifecycle policy version or whole-model permission')
    if not isinstance(policy['paths'], dict):
        raise InputError('Expected path ownership map')
    for path, owner in policy['paths'].items():
        pointer(path, root=True)
        if owner not in ('server', 'user', 'host'):
            raise InputError('Invalid data ownership class')
    for name in ('actions', 'resources', 'catalogs'):
        if not isinstance(policy[name], list) or not all(isinstance(item, str) for item in policy[name]):
            raise InputError(f'Expected string grants in {name}')
    attachments = policy.get('attachments', [])
    if not isinstance(attachments, list) or not all(isinstance(item, str) and ATTACHMENT.fullmatch(item)
                                                    for item in attachments):
        raise InputError('Attachment grants must name exact host-owned filenames')
    controls = policy.get('interactiveControls', [])
    if not isinstance(controls, list) or not all(isinstance(item, str) and item for item in controls):
        raise InputError('Interactive control grants must name exact native component IDs')
    for url in policy['resources']:
        resource_url(url)
    validate_display_policy(policy)
    validate_row_controls(policy.get('rowControls', []))
    if 'transitions' in policy:
        validate_transitions(policy['transitions'])
    if 'form' in policy:
        validate_form_policy(policy['form'], policy['actions'])


def author_policy(nodes, model, create, *, allow_whole_model=False):
    """Infer offline author permissions, never a trusted delivery identity."""
    result = {'schema': 'aicard-update-policy/v1', 'paths': {'/': 'server'},
              'actions': [], 'resources': [], 'allowWholeModel': allow_whole_model,
              'catalogs': sorted({create['catalogId'], *(node.get('catalogId', create['catalogId']) for node in nodes)})}
    resources, actions, controls, attachments = set(), set(), [], set()

    def own(path, owner):
        pointer(path, root=True)
        if path in result['paths'] and result['paths'][path] != owner:
            raise InputError(f'Conflicting inferred ownership at {path}')
        result['paths'][path] = owner

    def scan(value, cid=None, location=()):
        if isinstance(value, str):
            for match in URL.finditer(unescape(value)):
                raw = match.group()
                if raw.startswith('https://') and '${' not in raw:
                    for candidate in (raw, raw.rstrip('.,;)'), raw[:-1] if raw[-1] in '.,;?!' else raw):
                        try:
                            resource_url(candidate)
                        except InputError:
                            continue
                        resources.add(candidate)
        elif isinstance(value, list):
            for index, entry in enumerate(value):
                scan(entry, cid, location + (index,))
        elif isinstance(value, dict):
            if cid and ('event' in value
                        or (isinstance(value.get('call'), str) and protocol().is_action_function(value['call']))):
                actions.add(action_grant(cid, location, value))
            for key, entry in value.items():
                if key == 'resultPath' and 'dt_actionBindingsV1' in location:
                    own(entry, 'host')
                scan(entry, cid, location + (key,))

    for node in nodes:
        if node['component'] in HOST_CONTROLS:
            controls.append(node['id'])
        if is_writable_control(node):
            value = node.get('value')
            if isinstance(value, dict) and isinstance(value.get('path'), str) and value['path'].startswith('/'):
                own(value['path'], 'user')
        if node['component'] == 'File':
            # Infer only exact basenames referenced by the file in this offline draft.
            for field in ('url', 'previewUrl'):
                name = node.get(field)
                if isinstance(name, dict) and set(name) == {'path'} and isinstance(name['path'], str) and name['path'].startswith('/'):
                    name = read(model, pointer(name['path'], root=True))
                if isinstance(name, str) and ATTACHMENT.fullmatch(name):
                    attachments.add(name)
        scan(node, node['id'])
    scan(model)
    definitions = {node['id']: node for node in nodes}
    pending = [('root', None, (), False)]
    rows_by_placement = {}
    expanded = 0
    while pending:
        cid, scope_path, chain, symbolic = pending.pop()
        expanded += 1
        if cid in chain or len(chain) >= MAX_DEPTH or expanded > MAX_EXPANDED or cid not in definitions:
            raise InputError('Author row inference requires a bounded, closed component graph')
        node = definitions[cid]
        value = node.get('value')
        if (is_writable_control(node) and isinstance(value, dict) and isinstance(value.get('path'), str)
                and not value['path'].startswith('/')):
            if scope_path is None or value['path'] == '@index':
                raise InputError('Relative writable controls require a resolved row scope')
            source = scope_path[:-1]
            rows = read(model, source)
            if not isinstance(rows, list):
                raise InputError('Author row controls require a concrete array')
            identities = [row.get('id') if isinstance(row, dict) else None for row in rows]
            source_pointer = '/' + '/'.join(part.replace('~', '~0').replace('/', '~1') for part in source)
            rows_by_placement[(cid, source)] = {'id': cid, 'sourcePath': source_pointer,
                                               'identityPath': 'id', 'identities': identities}
            if rows:
                parts = scope_path + pointer('/' + value['path'])
                own('/' + '/'.join(part.replace('~', '~0').replace('/', '~1') for part in parts), 'user')
        for child, _, template in edges(node):
            if template is None:
                pending.append((child, scope_path, chain + (cid,), symbolic))
                continue
            if template.startswith('/'):
                source = pointer(template)
            elif scope_path is not None:
                source = scope_path + pointer('/' + template)
                if symbolic:
                    pending.append((child, source + ('0',), chain + (cid,), True))
                    continue
            else:
                raise InputError('Relative template requires a resolved outer row scope')
            rows = read(model, source)
            if not isinstance(rows, list):
                raise InputError('Author template source must resolve to an array')
            pending.extend((child, source + (str(i),), chain + (cid,), not rows)
                           for i in range(max(1, len(rows))))
    if rows_by_placement:
        result['rowControls'] = list(rows_by_placement.values())
    result.update(actions=sorted(actions), resources=sorted(resources))
    if controls:
        result['interactiveControls'] = sorted(controls)
    if attachments:
        result['attachments'] = sorted(attachments)
    displays = infer_result_text({'nodes': definitions, 'model': model, 'deleted': False}, result['actions'])
    if displays:
        result['hostResultText'] = displays
    validate_policy(result)
    return result


def message(op, surface, **fields):
    return {'version': 'v1.0', op: {'surfaceId': surface, **fields}}


def validate_wire(messages, *, outbound=False):
    _check_json_limits(messages)
    encoded = [canonical(item) for item in messages]
    budget = wire_budget(messages, encoded)
    aggregate = len(canonical(encoded if outbound else messages).encode())
    if aggregate > MAX_STATE:
        budget['envelopeBytes'] = aggregate
        raise WireBudgetError('Native payload exceeds the state byte budget', budget)
    if outbound and any(item['bytes'] > MAX_WIRE for item in budget['messages']):
        raise WireBudgetError('Native message exceeds the 64 KiB transport budget', budget)
    pending = list(messages)
    while pending:
        item = pending.pop()
        if isinstance(item, dict):
            if FORBIDDEN.intersection(item):
                raise InputError('Native state contains an unsafe property key')
            pending.extend(item.values())
        elif isinstance(item, list):
            pending.extend(item)
    errors, _ = validator.lint(messages, protocol())
    if errors:
        first = errors[0]
        raise InputError(f"Native Schema {first['code']} at {first['pointer']}: {first['message']}")


def wire_budget(messages, encoded=None):
    """Measure the compact UTF-8 records sent by the host adapter."""
    if encoded is None:
        encoded = [canonical(item) for item in messages]
    sizes = []
    for index, (item, record) in enumerate(zip(messages, encoded)):
        size = len(record.encode())
        entry = {'index': index, 'bytes': size}
        if isinstance(item, dict):
            op = next((key for key in item if key != 'version'), None)
            entry['operation'] = op
            payload = item.get(op)
            nodes = payload.get('components') if isinstance(payload, dict) else None
            if size > MAX_WIRE and isinstance(nodes, list):
                candidates = [{'id': node.get('id'), 'bytes': len(canonical(node).encode())}
                              for node in nodes if isinstance(node, dict)]
                entry['largestComponents'] = sorted(candidates, key=lambda node: -node['bytes'])[:5]
        sizes.append(entry)
    return {'totalBytes': sum(entry['bytes'] for entry in sizes),
            'maxMessageBytes': MAX_WIRE, 'maxTotalBytes': MAX_STATE, 'messages': sizes}


def validate_transport(messages, target):
    if target['profile'] == 'DT_A2UI_V1' and any(
            'updateDataModel' in item and item['updateDataModel']['value'] is None for item in messages):
        raise InputError('DT_A2UI_V1 delivery requires non-null data replacements')


def slots(value, path, at=()):
    if not path:
        yield value, at
    elif path[0] == '[]' and isinstance(value, list):
        for index, item in enumerate(value):
            yield from slots(item, path[1:], at + (index,))
    elif isinstance(value, dict) and path[0] in value:
        yield from slots(value[path[0]], path[1:], at + (path[0],))


def edges(node):
    for path, kind in component_slots(node['component']):
        for value, location in slots(node, path):
            if kind == 'id':
                yield value, location, None
            elif isinstance(value, list):
                for index, target in enumerate(value):
                    yield target, location + (index,), None
            elif isinstance(value, dict) and 'componentId' in value:
                yield value['componentId'], location + ('componentId',), value['path']


def active_ids(nodes):
    found, pending = set(), ['root'] if 'root' in nodes else []
    while pending:
        cid = pending.pop()
        if cid in found or cid not in nodes:
            continue
        found.add(cid)
        pending.extend(target for target, _, _ in edges(nodes[cid]))
    return found


def action_grant(cid, location, value):
    return digest([cid, list(location), value])


def has_dynamic(value):
    if isinstance(value, list):
        return any(has_dynamic(item) for item in value)
    if isinstance(value, dict):
        return 'path' in value or 'call' in value or any(has_dynamic(item) for item in value.values())
    return False


def selected_member(call, args):
    """Return the binding path of a literal objectGet key or arrayGet index, if any."""
    source = args.get('value')
    if not (isinstance(source, dict) and set(source) == {'path'} and isinstance(source['path'], str)
            and source['path'] != '@index'):
        return None
    selector = args.get('key' if call == 'objectGet' else 'index')
    if call == 'objectGet' and isinstance(selector, str) and selector:
        segment = selector.replace('~', '~0').replace('/', '~1')
    elif call == 'arrayGet' and type(selector) is int and selector >= 0:
        segment = str(selector)
    else:
        return None
    return source['path'] + ('' if source['path'] == '/' else '/') + segment


def date_format_text(format):
    if format == 'ISO':
        return '2000-01-01T00:00:00.000Z'
    output, index = [], 0
    while index < len(format):
        token = format[index]
        if token == "'":
            index += 1
            while index < len(format):
                if format[index] == "'":
                    if format[index:index + 2] == "''":
                        output.append("'")
                        index += 2
                        continue
                    index += 1
                    break
                output.append(format[index])
                index += 1
            continue
        end = index + 1
        while end < len(format) and format[end] == token:
            end += 1
        output.append('Month' if token == 'M' and end - index >= 3 else
                      'Day' if token == 'E' else 'AM' if token == 'a' else
                      '0' if token in 'yMdHhms' else format[index:end])
        index = end
    return ''.join(output)


def binding(model, scope, index, path):
    if path == '@index':
        if index is MISSING:
            raise InputError('@index requires a template item scope')
        return index
    if path.startswith('/'):
        return read(model, pointer(path, root=True))
    if scope is MISSING or not path:
        raise InputError(f'Relative binding requires a template item scope: {path}')
    return read(scope, pointer('/' + path))


def type_matches(value, expected):
    return {'string': lambda: isinstance(value, str), 'number': lambda: type(value) in (int, float),
            'boolean': lambda: type(value) is bool, 'array': lambda: isinstance(value, list),
            'object': lambda: isinstance(value, dict), 'integer': lambda: type(value) is int,
            'null': lambda: value is None}.get(expected, lambda: True)()


def literal_types(spec, shard, seen=()):
    if not isinstance(spec, dict):
        return set()
    ref = spec.get('$ref')
    if ref:
        if 'FunctionCall' in ref or ref.endswith('/DataBinding') or (shard, ref) in seen:
            return set()
        sub, owner = protocol().deref(ref, shard)
        return literal_types(sub, owner, seen + ((shard, ref),))
    types = spec.get('type', [])
    result = {types} if isinstance(types, str) else set(types)
    if 'enum' in spec:
        result |= {'string' for item in spec['enum'] if isinstance(item, str)}
    for branch in spec.get('oneOf', []) + spec.get('anyOf', []):
        result |= literal_types(branch, shard, seen)
    return result


def child_spec(spec, shard, segment, seen=()):
    if not isinstance(spec, dict):
        return {}, shard
    ref = spec.get('$ref')
    if ref and (shard, ref) not in seen:
        sub, owner = protocol().deref(ref, shard)
        found = child_spec(sub, owner, segment, seen + ((shard, ref),))
        if found[0]:
            return found
    prop = spec.get('items') if type(segment) is int else spec.get('properties', {}).get(segment)
    if isinstance(prop, dict):
        return prop, shard
    for key in ('allOf', 'anyOf', 'oneOf'):
        for branch in spec.get(key, []):
            found = child_spec(branch, shard, segment, seen)
            if found[0]:
                return found
    return {}, shard


def validate_graph(state, policy, *, empty=False, strict_effects=True):
    nodes, model, create = state['nodes'], state['model'], state['create']
    if state['deleted']:
        return
    if (len(nodes) > MAX_RETAINED or len(canonical([nodes, model, create]).encode()) > MAX_STATE):
        raise InputError('Retained native definitions or materialized state exceed budget')
    if create.get('catalogId') not in policy['catalogs']:
        raise InputError('Surface catalog is not granted by the current host')
    if create.get('sendDataModel') and not policy['allowWholeModel']:
        raise InputError('Whole-model sharing is not granted by the current host')
    if empty and not nodes and 'form' not in policy:
        return
    spec = protocol()
    graph_errors = validator._component_reference_diagnostics(
        {cid: (item, '/components/' + str(index)) for index, (cid, item) in enumerate(nodes.items())},
        spec, '', create['surfaceId'])
    first = next((item for item in graph_errors if item['severity'] == 'error'), None)
    if first:
        raise InputError(first['message'])
    ownership = [(pointer(path, root=True), owner) for path, owner in policy['paths'].items()]

    def owns_subtree(parts, expected):
        if overlaps(parts, ('card', 'flowStatus')):
            return False
        enclosing = [(p, owner) for p, owner in ownership if prefix(p, parts)]
        if not enclosing or max(enclosing, key=lambda item: len(item[0]))[1] != expected:
            return False
        return not any(prefix(parts, p) and owner != expected for p, owner in ownership)
    action_grants, resource_grants = set(policy['actions']), set(policy['resources'])
    attachment_grants = set(policy.get('attachments', []))
    control_grants = set(policy.get('interactiveControls', []))
    row_grants = {(grant['id'], pointer(grant['sourcePath'])): grant
                  for grant in policy.get('rowControls', [])}
    checked_rows = set()
    count = 0
    form_placements = []

    # Only a direct plain-text echo of a declared field is eligible. Never
    # extend this exception to computed links, Markdown or host results.
    active = active_ids(nodes)
    input_paths = {node['value']['path'] for ident, node in nodes.items()
                   if ident in active and node.get('component') == 'TextField'
                   and node.get('visible') is not False and isinstance(node.get('value'), dict)
                   and set(node['value']) == {'path'} and isinstance(node['value']['path'], str)
                   and node['value']['path'].startswith('/')}

    def resource_kind(cid, location):
        if 'event' in location and 'context' in location and 'args' not in location:
            return None
        key = next(part for part in reversed(location) if isinstance(part, str))
        if key in URL_FIELDS or key == 'openConversationId' and 'args' in location:
            return 'effect'
        if key in {'urls', 'current'} and 'args' in location:
            return 'effect'
        if location == ('fallbackMarkdown',) or (location == ('content',) and nodes[cid]['component'] == 'Markdown'):
            return 'markdown'
        if location == ('text',) and nodes[cid]['component'] == 'Text':
            return 'text'
        return None

    def check_resource(value, cid, location):
        kind = resource_kind(cid, location)
        if isinstance(value, str):
            field = next(part for part in reversed(location) if isinstance(part, str))
            if (kind == 'effect' and field != 'openConversationId'
                    and value and value not in resource_grants and not http_granted(policy, cid, location, value)
                    and not (nodes[cid]['component'] == 'File' and value in attachment_grants)):
                raise InputError(f'Unregistered URL field at {cid}/{location[0]}')
            if kind == 'effect' and field != 'openConversationId':
                return
            if kind == 'markdown':
                value = unescape(value)
                if MARKDOWN_HTML.search(MARKDOWN_MENTION.sub('', value)):
                    raise InputError(f'Raw HTML resource markup is unqualified at {cid}/{location[0]}')
                for match in MARKDOWN_DESTINATION.finditer(value):
                    target = MARKDOWN_URL.match(value, match.end())
                    if target is None or ((target.group(1) or target.group(2)) not in resource_grants
                            and not http_granted(policy, cid, location, target.group(1) or target.group(2))):
                        raise InputError(f'Unregistered Markdown destination at {cid}/{location[0]}')
            if kind in {'markdown', 'text'} and UNQUALIFIED_LINK.search(value):
                raise InputError(f'Unregistered link at {cid}/{location[0]}')
            for match in URL.finditer(value):
                raw = match.group()
                if kind == 'text':
                    # Web Text strips a single sentence terminator and keeps ')'.
                    candidates = (raw[:-1] if raw[-1] in '.,;?!' else raw,)
                else:
                    candidates = (raw, raw.rstrip('.,;)'))
                if not any(url in resource_grants or http_granted(policy, cid, location, url) for url in candidates):
                    raise InputError(f'Unregistered resource at {cid}/{location[0]}')
        elif isinstance(value, list):
            for entry in value:
                check_resource(entry, cid, location)
        elif isinstance(value, dict):
            for key, entry in value.items():
                # Text renders a resolved container's strings as one text property.
                check_resource(entry, cid, location if kind == 'text' else location + (key,))

    def check_interpolated_text(value, cid, location, scope_path, symbolic):
        template = value['args']['value']
        literal = isinstance(template, str)
        if isinstance(template, dict) and set(template) == {'path'} and isinstance(template['path'], str):
            path = pointer(template['path'])
            if not owns_subtree(path, 'server'):
                raise InputError(f'Interpolated text requires server-owned strings: {cid}/{location[0]}')
            template = read(model, path)
        if not isinstance(template, str) or '\\${' in template:
            raise InputError(f'Unsupported interpolation at {cid}/{location[0]}; provide a trusted string')

        choices = {}
        for match in TEXT_INTERPOLATION.finditer(template):
            ref = match.group(1)
            if not ref.startswith('/') and (scope_path is None or not literal):
                raise InputError(f'Interpolation requires a resolved template scope: {cid}/{location[0]}')
            path = pointer(ref) if ref.startswith('/') else scope_path + pointer('/' + ref)
            text = read(model, path)
            display = result_text_grant(state, policy, cid, ref) if ref.startswith('/') and resource_kind(cid, location) == 'text' else None
            if display is not None:
                if not owns_subtree(path, 'host'):
                    raise InputError('Host-result Text must retain host-owned state')
                values = display.get('values', ['' if text is MISSING else text])
            elif owns_subtree(path, 'server'):
                if symbolic and not ref.startswith('/') and text is MISSING:
                    values = ['']
                elif isinstance(text, str) or type(text) in (int, float) and math.isfinite(text):
                    values = [str(text)]
                else:
                    raise InputError(f'Interpolation requires resolved strings or finite numbers: {cid}/{location[0]}')
            else:
                raise InputError(f'Interpolation requires server-owned values or granted host results: {cid}/{location[0]}')
            if any(not isinstance(item, str) or '${' in item for item in values):
                raise InputError(f'Unsupported interpolation at {cid}/{location[0]}')
            choices[ref] = values
        from itertools import product
        if math.prod(len(values) for values in choices.values()) > 128:
            raise InputError('Finite result interpolation exceeds the output validation budget')
        for values in product(*choices.values()):
            selected = dict(zip(choices, values))
            resolved = TEXT_INTERPOLATION.sub(lambda match: selected[match.group(1)], template)
            if '${' in resolved:
                raise InputError(f'Unsupported interpolation at {cid}/{location[0]}; provide a trusted string')
            check_resource(resolved, cid, location)

    def check_value(value, scope, scope_path, index, cid, location, shape, shard, symbolic, numeric_text_output=True):
        kind = resource_kind(cid, location)
        if isinstance(value, str):
            check_resource(value, cid, location)
        elif isinstance(value, list):
            for i, entry in enumerate(value):
                sub, owner = child_spec(shape, shard, i)
                check_value(entry, scope, scope_path, index, cid, location + (i,), sub, owner, symbolic)
        elif isinstance(value, dict):
            if set(value) == {'path'} and isinstance(value['path'], str):
                path = value['path']
                display = (result_text_grant(state, policy, cid, path)
                           if strict_effects and kind == 'text' and path.startswith('/') else None)
                result = MISSING if symbolic and not path.startswith('/') else binding(model, scope, index, path)
                numeric_text = (numeric_text_output and kind == 'text' and type(result) in (int, float)
                                and math.isfinite(result))
                if strict_effects and kind is not None and path != '@index':
                    parts = (pointer(path, root=True) if path.startswith('/') else
                             scope_path + pointer('/' + path) if scope_path is not None else None)
                    if display is not None and not owns_subtree(parts, 'host'):
                        raise InputError('Host-result Text must retain host-owned state')
                    echo = (kind == 'text' and path in input_paths and nodes[cid]['text'] == value
                            and owns_subtree(parts, 'user') and isinstance(result, str)
                            and '://' not in result and not URL.search(result) and not UNQUALIFIED_LINK.search(result))
                    if parts is None or not (owns_subtree(parts, 'server') or display is not None or numeric_text or echo):
                        raise InputError(f'Resource binding requires a server-owned value: {cid}/{location[0]}')
                    if display is not None:
                        for possible in display.get('values', []):
                            check_resource(possible, cid, location)
                    if kind == 'effect' and location[-1] == 'openConversationId':
                        raise InputError(f'Conversation destinations require a fixed action grant: {cid}')
                if symbolic and not path.startswith('/'):
                    if strict_effects and kind in {'effect', 'markdown'}:
                        raise InputError(f'Resource binding requires a resolved template row: {cid}/{location[0]}')
                    if path != '@index':
                        pointer('/' + path)
                    return
                expected = literal_types(shape, shard)
                if type(result) is float and not math.isfinite(result):
                    raise InputError('Bindings require finite numbers: ' + path)
                if result is MISSING:
                    host_result = ((not strict_effects or kind is None or display is not None) and path.startswith('/')
                                   and owns_subtree(pointer(path, root=True), 'host'))
                    if not host_result:
                        raise InputError(f'Binding has no value: {path}')
                elif expected and not any(type_matches(result, t) for t in expected) and not numeric_text:
                    hint = ' Only Text.text admits finite numeric bindings; other string properties require formatNumber and numeric controls require numbers.' if 'string' in expected else ''
                    actual = next((t for t in ('null', 'boolean', 'integer', 'number', 'string', 'array', 'object')
                                   if type_matches(result, t)), 'unknown')
                    raise InputError(f'Binding has the wrong type: {path} at {cid}/{location[0]}. '
                                     + 'Expected ' + ' or '.join(sorted(expected)) + '; got ' + actual + '.' + hint)
                elif result is not MISSING:
                    check_resource(result, cid, location)
                return
            call = value.get('call')
            if 'event' in value or isinstance(call, str) and spec.is_action_function(call):
                if action_grant(cid, location, value) not in action_grants:
                    raise InputError(f'Action placement or arguments are not granted: {cid}/{location[0]}')
            function = spec.function_spec(call) if isinstance(call, str) else None
            if function:
                expected = literal_types(shape, shard)
                result_type = function['returnType']
                numeric_text = numeric_text_output and kind == 'text' and result_type in ('number', 'integer')
                if expected and result_type not in (None, 'any', 'void') and result_type not in expected and not numeric_text:
                    hint = ' Only Text.text admits numeric expressions; other string properties require formatNumber and numeric controls require numbers.' if 'string' in expected else ''
                    raise InputError(f'Function result has the wrong placement type: {call} at {cid}/{location[0]}.' + hint)
                if call == '@index' and index is MISSING and not symbolic:
                    raise InputError('@index requires a template item scope')
            if strict_effects and isinstance(call, str) and kind is not None:
                if kind in {'text', 'markdown'} and call == 'formatString':
                    check_interpolated_text(value, cid, location, scope_path, symbolic)
                    return
                if call == 'cond' and location[-1] != 'openConversationId':
                    for branch in ('then', 'else'):
                        check_value(value['args'][branch], scope, scope_path, index, cid,
                                    location, shape, shard, symbolic, numeric_text_output=numeric_text_output)
                    condition, owner = function['args_props']['if']
                    check_value(value['args']['if'], scope, scope_path, index, cid,
                                location + ('args', 'if'), condition, owner, symbolic)
                    return
                if kind == 'text' and call in TEXT_OUTPUT_ARGS and isinstance(value.get('args'), dict):
                    member = selected_member(call, value['args'])
                    if member is not None and not (symbolic and not member.startswith('/')):
                        container = binding(model, scope, index, value['args']['value']['path'])
                        expected_container = dict if call == 'objectGet' else list
                        if not isinstance(container, expected_container):
                            raise InputError(f'{call} requires a bound {"object" if call == "objectGet" else "array"}: {cid}/{location[0]}')
                        try:
                            if binding(model, scope, index, member) is MISSING:
                                member = None
                        except InputError:
                            member = None
                    for key, entry in value['args'].items():
                        if call == 'formatDate' and key == 'format':
                            format = entry
                            if isinstance(entry, dict) and set(entry) == {'path'}:
                                format = binding(model, scope, index, entry['path'])
                            if not isinstance(format, str):
                                raise InputError(f'Date formats require a literal or resolved bound string: {cid}/{location[0]}')
                            display = (result_text_grant(state, policy, cid, entry['path'])
                                       if isinstance(entry, dict) and set(entry) == {'path'} and entry['path'].startswith('/') else None)
                            formats = display.get('values', [format]) if display is not None else [format]
                            for possible in formats:
                                rendered = date_format_text(possible)
                                if '://' in rendered or URL.search(rendered) or UNQUALIFIED_LINK.search(rendered):
                                    raise InputError(f'Link-bearing date formats are unqualified: {cid}/{location[0]}; use trusted bound text')
                        sub, owner = function['args_props'].get(key, ({}, shard))
                        if key not in TEXT_OUTPUT_ARGS[call]:
                            check_value(entry, scope, scope_path, index, cid, location + ('args', key),
                                        sub, owner, symbolic)
                        elif key == 'value' and member is not None:
                            # Only the selected member reaches the text, not its siblings.
                            check_value({'path': member}, scope, scope_path, index, cid, location,
                                        {}, shard, symbolic)
                        elif isinstance(entry, (list, dict)) and not (
                                isinstance(entry, dict) and ('path' in entry or 'call' in entry)):
                            if has_dynamic(entry):
                                raise InputError(f'Computed text requires literal or bound containers: {cid}/{location[0]}')
                            check_resource(entry, cid, location)
                        else:
                            check_value(entry, scope, scope_path, index, cid, location, sub, owner, symbolic,
                                        numeric_text_output=False)
                    return
                formatted = kind in {'text', 'markdown'} and call == 'formatNumber'
                numeric = kind == 'text' and function and function['returnType'] in ('number', 'integer')
                if not (formatted or numeric):
                    raise InputError(f'Computed resource or link text is unqualified at {cid}/{location[0]}; use a trusted binding')
            for key, entry in value.items():
                if key == 'resultPath' and 'dt_actionBindingsV1' in location:
                    if not owns_subtree(pointer(entry, root=True), 'host'):
                        raise InputError(f'Host action writeback path is not granted: {cid}')
                sub, owner = child_spec(shape, shard, key)
                check_value(entry, scope, scope_path, index, cid, location + (key,), sub, owner, symbolic)

    def visit(cid, scope=MISSING, scope_path=None, index=MISSING, chain=(), symbolic=False):
        nonlocal count
        if cid in chain or len(chain) >= MAX_DEPTH:
            raise InputError('Static or template reference cycle or excessive depth')
        count += 1
        if count > MAX_EXPANDED:
            raise InputError('Expanded component graph exceeds budget')
        node = nodes[cid]
        writable = is_writable_control(node)
        if 'form' in policy and (writable or node['component'] == 'Button'):
            form_placements.append((node, scope_path is not None or symbolic))
        if node.get('catalogId', create.get('catalogId')) not in policy['catalogs']:
            raise InputError(f'Component catalog is not granted: {cid}')
        if node['component'] in HOST_CONTROLS and cid not in control_grants:
            raise InputError(f'Host picker or upload capability is not granted: {cid}')
        if writable:
            value = node.get('value')
            if isinstance(value, dict) and isinstance(value.get('path'), str):
                path = value['path']
                if path.startswith('/'):
                    parts = pointer(path, root=True)
                else:
                    if scope_path is None or path == '@index':
                        raise InputError(f'Writable control requires a user-owned absolute binding or granted row scope: {cid}')
                    source = scope_path[:-1]
                    grant = row_grants.get((cid, source))
                    if grant is None:
                        raise InputError(f'Writable relative control requires stable row identity grants: {cid}')
                    if (cid, source) not in checked_rows:
                        rows = read(model, source)
                        identity = pointer('/' + grant['identityPath'])
                        if (not isinstance(rows, list)
                                or [read(row, identity) for row in rows] != grant['identities']
                                or any(not owns_subtree(source + (str(i),) + identity, 'server')
                                       for i in range(len(rows)))):
                            raise InputError(f'Row identities changed or are not server-owned: {cid}')
                        checked_rows.add((cid, source))
                    parts = scope_path + pointer('/' + path)
                    if symbolic:
                        if grant['identities']:
                            raise InputError(f'Symbolic row control requires an empty identity grant: {cid}')
                        parts = None
                if parts is not None and not owns_subtree(parts, 'user'):
                    raise InputError(f'Writable control requires a user-owned absolute binding: {cid}')
        props = spec.component_props(node['component'])['props']
        for prop, value in node.items():
            shape, shard = props.get(prop, ({}, ''))
            check_value(value, scope, scope_path, index, cid, (prop,), shape, shard, symbolic)
        for child, _, template in edges(node):
            if template is None:
                visit(child, scope, scope_path, index, chain + (cid,), symbolic)
            else:
                if symbolic and not template.startswith('/'):
                    pointer('/' + template)
                    nested = scope_path + pointer('/' + template) + ('0',) if scope_path is not None else None
                    visit(child, scope_path=nested, chain=chain + (cid,), symbolic=True)
                    continue
                data = binding(model, scope, index, template)
                if not isinstance(data, list):
                    raise InputError(f'Template source must resolve to an array: {template}')
                source_path = (pointer(template, root=True) if template.startswith('/') else
                               scope_path + pointer('/' + template))
                if not data:
                    visit(child, scope_path=source_path + ('0',), chain=chain + (cid,), symbolic=True)
                for i, item in enumerate(data):
                    visit(child, item, source_path + (str(i),), i, chain + (cid,))

    visit('root')
    if 'form' in policy:
        return validate_form(policy['form'], model, form_placements)
