"""Scope resource exceptions and host-result display without granting delivery."""
from functools import lru_cache
from ipaddress import IPv4Address
from urllib.parse import urlsplit
import re

from .core import InputError, canonical
from .data_patch import MISSING, pointer, prefix, read
from .resources import protocol, validator


def resource_url(url, scheme='https'):
    try:
        if (not isinstance(url, str) or len(url) > 65536
                or re.search(r'[\s\\<>"\x00-\x1f\x7f]', url)):
            raise InputError('Resource grants require an exact URL without whitespace or control characters')
        parsed = urlsplit(url)
        if (parsed.scheme != scheme or not parsed.hostname or '@' in parsed.netloc
                or parsed.netloc.endswith(':') or re.search(r'[%\x80-\uffff]', parsed.netloc)
                or '*' in parsed.netloc or parsed.port is not None and not 1 <= parsed.port <= 65535):
            raise InputError('Resource grants require exact ' + scheme.upper() + ' URLs without credentials')
        if ':' not in parsed.hostname and (not re.fullmatch(r'[A-Za-z0-9_][A-Za-z0-9_.-]*', parsed.hostname)
                                           or '..' in parsed.hostname or len(parsed.hostname) > 253):
            raise InputError('Resource grants require a valid hostname')
        if re.fullmatch(r'(?:[0-9]+|0x[0-9a-f]+)', parsed.hostname.rstrip('.').split('.')[-1], re.I):
            IPv4Address(parsed.hostname)
    except InputError:
        raise
    except ValueError as error:
        raise InputError('Invalid resource grant URL') from error
    return url


def validate_display_policy(policy):
    for name in ('httpResources', 'hostResultText'):
        grants = policy.get(name, [])
        if not isinstance(grants, list) or len(grants) > 128:
            raise InputError('Expected at most 128 ' + name + ' grants')
        seen = set()
        for grant in grants:
            if not isinstance(grant, dict) or not isinstance(grant.get('id'), str) or not grant['id']:
                raise InputError('Display grants require an exact component ID')
            if name == 'httpResources':
                if set(grant) != {'id', 'propertyPath', 'url'}:
                    raise InputError('HTTP exceptions require id, propertyPath and exact url')
                location = grant['propertyPath']
                if (not isinstance(location, list) or not location
                        or any(not isinstance(part, str) and not (type(part) is int and part >= 0)
                               for part in location)):
                    raise InputError('HTTP exceptions require an exact property placement')
                resource_url(grant['url'], 'http')
            else:
                if set(grant) - {'values'} != {'id', 'path', 'action'}:
                    raise InputError('Host-result Text grants require id, path and producer action digest')
                parts = pointer(grant['path'])
                if (not parts or parts[0] != 'ui' or not isinstance(grant['action'], str)
                        or not re.fullmatch(r'[0-9a-f]{64}', grant['action'])
                        or grant['action'] not in policy['actions']):
                    raise InputError('Host-result Text requires an approved action and a /ui/ result leaf')
                values = grant.get('values')
                if 'values' in grant and (not isinstance(values, list) or not values or len(values) > 128
                        or any(not isinstance(value, str) or len(value) > 65536 for value in values)
                        or len(set(values)) != len(values)):
                    raise InputError('Finite result values require distinct bounded strings')
            marker = canonical(grant)
            if marker in seen:
                raise InputError('Duplicate display grant')
            seen.add(marker)


def http_granted(policy, cid, location, url):
    return {'id': cid, 'propertyPath': list(location), 'url': url} in policy.get('httpResources', [])


@lru_cache(maxsize=40)
def result_schema(call):
    return validator.explain(protocol(), call).get('resultSchema')


def result_shapes(schema, parts):
    if not isinstance(schema, dict):
        return []
    if not parts:
        return [schema]
    result = []
    child = schema.get('properties', {}).get(parts[0])
    if child is not None:
        result.extend(result_shapes(child, parts[1:]))
    for combination in ('oneOf', 'anyOf', 'allOf'):
        for branch in schema.get(combination, []):
            result.extend(result_shapes(branch, parts))
    return result


def host_result_producers(native):
    from .update_validation import action_grant, edges, MAX_DEPTH, MAX_EXPANDED
    nodes = native['nodes']
    found = []

    def visit(value, cid, location):
        if isinstance(value, list):
            for index, item in enumerate(value):
                visit(item, cid, location + (index,))
        elif isinstance(value, dict):
            metadata = value.get('metadata', {})
            extensions = metadata.get('extensions', {}) if isinstance(metadata, dict) else {}
            bindings = extensions.get('dt_actionBindingsV1', {}) if isinstance(extensions, dict) else {}
            if isinstance(bindings, dict):
                for slot, binding in bindings.items():
                    action = value.get(slot)
                    action_location = location + (slot,)
                    if isinstance(action, dict) and isinstance(action.get('functionCall'), dict):
                        action = action['functionCall']
                        action_location += ('functionCall',)
                    if (isinstance(action, dict) and action.get('call') in protocol().host_actions
                            and isinstance(binding, dict) and isinstance(binding.get('resultPath'), str)):
                        found.append({'action': action_grant(cid, action_location, action),
                                      'resultPath': binding['resultPath'], 'call': action['call'],
                                      'args': action.get('args', {})})
            for key, item in value.items():
                if key != 'metadata':
                    visit(item, cid, location + (key,))

    pending = [('root', None, ())] if 'root' in nodes and not native['deleted'] else []
    count = 0
    while pending:
        cid, scope, chain = pending.pop()
        if cid in chain or len(chain) >= MAX_DEPTH:
            raise InputError('Host-result producer graph has a cycle or excessive depth')
        count += 1
        if count > MAX_EXPANDED:
            raise InputError('Host-result producer expansion exceeds budget')
        visit(nodes[cid], cid, ())
        for child, _, template in edges(nodes[cid]):
            if template is None:
                pending.append((child, scope, chain + (cid,)))
            else:
                path = pointer(template) if template.startswith('/') else (
                    scope + pointer('/' + template) if scope is not None else None)
                if path is None:
                    raise InputError('Host-result producer requires a resolved template scope')
                rows = read(native['model'], path)
                if not isinstance(rows, list):
                    raise InputError('Host-result producer template must resolve to an array')
                pending.extend((child, path + (str(index),), chain + (cid,)) for index in range(len(rows)))
    return found


def matching_result(native, grant):
    parts = pointer(grant['path'])
    producers = [item for item in host_result_producers(native)
                 if prefix(pointer(item['resultPath']), parts) or prefix(parts, pointer(item['resultPath']))]
    if len(producers) != 1 or producers[0]['action'] != grant['action']:
        raise InputError('Host-result Text must match exactly one mounted producer and result path')
    producer = producers[0]
    field = parts[len(pointer(producer['resultPath'])):]
    shapes = result_shapes(result_schema(producer['call']), field)
    if not field or not shapes or any(shape.get('type') != 'string' and not isinstance(shape.get('const'), str)
                                      for shape in shapes):
        raise InputError('Host-result Text must read a declared string result leaf')
    values = grant.get('values')
    if values is not None:
        if producer['call'] == 'showModal' and field == ('data', 'selectedId'):
            buttons = producer['args'].get('buttons')
            expected = ['', *[button.get('id') for button in buttons]] if isinstance(buttons, list) and buttons and all(
                isinstance(button, dict) for button in buttons) else []
        elif field == ('status',):
            expected = [shape.get('const') for shape in shapes]
        else:
            expected = []
        if not expected or any(not isinstance(value, str) for value in expected) or set(expected) != set(values):
            raise InputError('Finite host-result values must exhaust the approved producer output')
    initial = read(native['model'], parts)
    if initial is not MISSING:
        if not isinstance(initial, str) or values is not None and initial not in values:
            raise InputError('Host-result initial value differs from its approved string result')
        for shape in shapes:
            if 'maxLength' in shape and len(initial) > shape['maxLength']:
                raise InputError('Host-result initial value exceeds its result contract')
    return producer


def infer_result_text(native, actions):
    from .update_validation import active_ids
    grants = []
    producers = host_result_producers(native)
    for cid in sorted(active_ids(native['nodes'])):
        node = native['nodes'][cid]
        if node.get('component') != 'Text':
            continue
        for binding in _bindings(node.get('text'), native['model']):
            path = binding.get('path')
            if not isinstance(path, str) or not path.startswith('/ui/'):
                continue
            parts = pointer(path)
            for producer in producers:
                root = pointer(producer['resultPath'])
                if producer['action'] not in actions or not prefix(root, parts):
                    continue
                grant = {'id': cid, 'path': path, 'action': producer['action']}
                field = parts[len(root):]
                if producer['call'] == 'showModal' and field == ('data', 'selectedId'):
                    buttons = producer['args'].get('buttons')
                    if isinstance(buttons, list) and buttons and all(
                            isinstance(button, dict) and isinstance(button.get('id'), str) for button in buttons):
                        grant['values'] = list(dict.fromkeys(['', *[button['id'] for button in buttons]]))
                elif field == ('status',):
                    shapes = result_shapes(result_schema(producer['call']), field)
                    if shapes and all(isinstance(shape.get('const'), str) for shape in shapes):
                        grant['values'] = list(dict.fromkeys(shape['const'] for shape in shapes))
                matching_result(native, grant)
                if grant not in grants:
                    grants.append(grant)
    return grants


def result_text_grant(native, policy, cid, path):
    matches = [grant for grant in policy.get('hostResultText', []) if grant['id'] == cid and grant['path'] == path]
    if not matches:
        return None
    if len(matches) != 1:
        raise InputError('Ambiguous host-result Text grant')
    matching_result(native, matches[0])
    return matches[0]


def result_text_qualification(native, policy):
    from .update_validation import active_ids
    pending = []
    for grant in policy.get('hostResultText', []):
        if native['deleted'] or grant['id'] not in active_ids(native['nodes']):
            continue
        node = native['nodes'][grant['id']]
        if node.get('component') != 'Text' or not any(
                binding.get('path') == grant['path'] for binding in _bindings(node.get('text'), native['model'])):
            continue
        matching_result(native, grant)
        if 'values' not in grant:
            pending.append(grant)
    return {'status': 'UNQUALIFIED' if pending else 'qualified', 'deliveryEligible': not pending,
            'hostResultText': pending,
            'reason': 'Arbitrary host text can create navigable links; result admission and navigation require a trusted runtime guard.' if pending else ''}


def _bindings(value, model=None):
    from .update_validation import selected_member
    if isinstance(value, dict):
        if set(value) == {'path'}:
            yield value
        call, args = value.get('call'), value.get('args')
        if call in ('objectGet', 'arrayGet') and isinstance(args, dict):
            member = selected_member(call, args)
            if member is not None:
                yield {'path': member}
                for key, item in value.items():
                    if key == 'args':
                        item = {name: argument for name, argument in args.items() if name != 'value'}
                    yield from _bindings(item, model)
                return
        if call == 'formatString' and isinstance(args, dict) and model is not None:
            template = args.get('value')
            if (isinstance(template, dict) and set(template) == {'path'}
                    and isinstance(template['path'], str) and template['path'].startswith('/')):
                resolved = read(model, pointer(template['path']))
                if isinstance(resolved, str):
                    yield from _bindings(resolved, model)
        for item in value.values():
            yield from _bindings(item, model)
    elif isinstance(value, list):
        for item in value:
            yield from _bindings(item, model)
    elif isinstance(value, str):
        for path in re.findall(r'\$\{(/[^{}]+)\}', value):
            yield {'path': path}


def update_result_text_qualification(native, delta, target, policy, *, delivery=False, adapter=None):
    from copy import deepcopy
    from .state import fold
    current = deepcopy(native)
    frames = []
    for wire in [None, *delta]:
        if wire is not None:
            fold(current, wire, target)
        qualification = result_text_qualification(current, policy)
        frames.append({name: qualification[name] for name in ('status', 'deliveryEligible')})
        if delivery:
            require_result_text_delivery(current, policy, target, adapter)
    eligible = all(frame['deliveryEligible'] for frame in frames)
    return {'status': 'qualified' if eligible else 'UNQUALIFIED', 'deliveryEligible': eligible,
            'scope': 'host-result-resource-effects', 'clientVerified': False, 'frames': frames}


def require_result_text_delivery(native, policy, target, adapter):
    qualification = result_text_qualification(native, policy)
    if qualification['deliveryEligible']:
        return
    authorize = getattr(adapter, 'authorize_result_text', None)
    admission = authorize(target, qualification['hostResultText']) if callable(authorize) else None
    if (not isinstance(admission, dict) or admission.get('target') != target
            or admission.get('hostResultText') != qualification['hostResultText']
            or admission.get('resultAdmission') is not True or admission.get('linkAuthorization') is not True
            or not isinstance(admission.get('sourceSha256'), str)
            or not re.fullmatch(r'[0-9a-f]{64}', admission['sourceSha256'])):
        raise InputError('Host-result Text delivery requires trusted source-bound result admission and navigation authorization')
