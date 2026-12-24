"""Field recipes, graph ownership and host contract validation."""
import copy
from functools import lru_cache
import re

from a2ui_contracts.rules import paths

from . import ROUTE
from .core import InputError, canonical

CATALOG = 'https://dingtalk.com/card/a2ui/catalogs/public/catalog.json'
COMPONENTS = frozenset(('Text', 'Markdown', 'Column', 'Row', 'Card', 'Divider',
    'List', 'Tag', 'Button', 'TextField', 'ChoicePicker', 'ProgressBar', 'Table',
    'Chart', 'Tabs', 'CollapsiblePanel', 'NumberInput', 'DateTimeInput', 'Switch', 'CheckBox'))
if ROUTE == 'tree':
    COMPONENTS |= {'CardHeader', 'Icon', 'Stack'}
else:
    # HTML lowering retains its targeted navigation diagnostic for Link.
    COMPONENTS |= {'Link'}
LIST = frozenset(('Column', 'Row', 'CollapsiblePanel', 'List'))
SINGLE = frozenset(('Card', 'Button'))
INPUTS = frozenset(('TextField', 'ChoicePicker', 'NumberInput', 'DateTimeInput', 'Switch', 'CheckBox'))
LIMIT = 256 if ROUTE == 'tree' else 200
MAX_COMPONENT_DEPTH = 16
HOST_FUNCTIONS = {'copyText', 'openChat', 'previewImages', 'previewVideo', 'promptText', 'showConfirm', 'showModal'}
MARKDOWN_NAVIGATION = re.compile(r'\]\s*\(|\]\s*\[|^\s*\[[^\]]+\]:|https?://|<\s*(?:a|img)\b', re.M | re.I)
PROTOTYPE_KEYS = {'__proto__', 'constructor', 'prototype'}


@lru_cache(maxsize=1)
def offline_icon_names():
    from .resources import protocol, validator
    return frozenset(item['name'] for item in validator.explain(protocol(), 'IconName')['items'])


# This Skill policy is narrower than the native ColorToken enum. Check only
# unambiguous text tokens on supported container background properties.
TEXT_BACKGROUND_ALTERNATIVES = {
    **{f'common_level{level}_base_color': ('common_bg_color', 'common_fg_z1_color')
       for level in range(1, 5)},
    **{f'extended_{hue}6_color': (f'extended_{hue}0_color',)
       for hue in ('blue', 'darkgreen', 'deeppurple', 'green', 'magenta',
                   'orange', 'purple', 'red', 'yellow')},
}


def color_role_diagnostics(messages, source_map, location_space):
    """Report authored text tokens used as surfaces without rewriting colors."""
    diagnostics = []
    for message in messages:
        for node in message.get('updateComponents', {}).get('components', []):
            token = node.get('backgroundColorToken')
            if node.get('component') not in {'Row', 'Column', 'Card', 'Stack'} or not isinstance(token, str):
                continue
            if token in TEXT_BACKGROUND_ALTERNATIVES:
                code = 'COLOR_ROLE_MISMATCH'
                suggestions = list(TEXT_BACKGROUND_ALTERNATIVES[token])
                problem = 'uses text token'
            elif ROUTE == 'tree' and token in {'extended_HUE0_color', 'extended_HUE1_color', 'extended_HUE6_color'}:
                code = 'COLOR_TOKEN_PLACEHOLDER'
                suggestions = ['common_fg_z1_color', 'extended_blue0_color']
                problem = 'uses the documentation placeholder'
            else:
                continue
            reason = (f"{node['component']}.backgroundColorToken {problem} {token}. "
                      'Use ' + ' or '.join(suggestions) + ' for this surface; repair the authored source.')
            diagnostics.append({'code': code, 'severity': 'error',
                                'component': node['component'], 'componentId': node['id'],
                                'property': 'backgroundColorToken', 'original': token,
                                'location': source_map[node['id']] + '/backgroundColorToken',
                                'locationSpace': location_space, 'suggestedTokens': suggestions,
                                'reason': reason})
    return diagnostics


def audit_value(value):
    if isinstance(value, dict):
        if set(value) & ({'url', 'darkUrl', 'functionCall'} | PROTOTYPE_KEYS):
            raise InputError('External resources, host effects and prototype keys are outside this profile')
        if isinstance(value.get('call'), str) and value['call'] in HOST_FUNCTIONS:
            raise InputError('Host effects are outside this profile: ' + value['call'])
        for child in value.values():
            audit_value(child)
    elif isinstance(value, list):
        for child in value:
            audit_value(child)


def field_recipe(host, key):
    if not isinstance(key, str) or key not in host['fields']:
        raise InputError('Unknown registered field: ' + str(key))
    f = host['fields'][key]
    node = {'value': {'path': host['fieldRoles'][key]}}
    kind = f['type']
    if kind == 'string':
        node.update(component='TextField', label=f['label'])
        multiline = host.get('authoringHints', {}).get('fields', {}).get(key, {}).get('multiline')
        if multiline is not None:
            if type(multiline) is not bool:
                raise InputError('Multiline authoring hint must be boolean: ' + key)
            node['variant'] = 'longText' if multiline else 'shortText'
    elif kind == 'integer':
        node.update(component='NumberInput', label=f['label'], precision=0)
        for a, b in (('minimum', 'min'), ('maximum', 'max')):
            if a in f:
                node[b] = f[a]
    elif kind == 'date':
        node.update(component='DateTimeInput', label=f['label'], enableDate=True, enableTime=False)
    elif kind == 'boolean':
        node.update(component='Switch', size='normal')
    elif kind == 'choice[]':
        node.update(component='ChoicePicker', label=f['label'], options=copy.deepcopy(f['options']),
                    variant='mutuallyExclusive' if f.get('maxItems') == 1 else 'multipleSelection', displayStyle='chips')
    else:
        raise InputError('Unsupported registered field type: ' + kind)
    return node


def required_checks(host):
    from a2ui_contracts.fields import field_checks
    return field_checks(host, list(host["fields"]))


def action_recipe(host, ref='reply.continue'):
    if ref != 'reply.continue' or ref not in host['actionRegistry'] or not host.get('event'):
        raise InputError('Unknown registered action: ' + str(ref))
    return {'action': {'event': copy.deepcopy(host['event'])}, 'checks': required_checks(host)}


def recipes(host):
    return {'fields': {k: field_recipe(host, k) for k in host['fields']},
            'actions': {k: action_recipe(host, k) for k in host['actionRegistry']}}


def child_slots(node):
    """Yield mutable child-reference slots after lowering."""
    kind = node.get('component')
    if kind in LIST:
        if 'child' in node or not isinstance(node.get('children'), list):
            raise InputError(kind + ' requires a literal children array')
        yield from ((node['children'], index) for index in range(len(node['children'])))
    elif kind in SINGLE:
        if 'children' in node or 'child' not in node:
            raise InputError(kind + ' requires one child')
        yield node, 'child'
    elif kind == 'Tabs':
        if 'child' in node or 'children' in node or not isinstance(node.get('tabs'), list) or not node['tabs']:
            raise InputError('Tabs requires a nonempty tabs array')
        if any(not isinstance(t, dict) or 'child' not in t for t in node['tabs']):
            raise InputError('Each tab requires a child')
        yield from ((tab, 'child') for tab in node['tabs'])
    elif kind == 'Stack':
        if 'children' in node or 'child' not in node:
            raise InputError('Stack requires a base child')
        yield node, 'child'
        overlays = node.get('overlays', [])
        if not isinstance(overlays, list) or any(not isinstance(o, dict) or 'child' not in o for o in overlays):
            raise InputError('Stack overlays require child slots')
        yield from ((overlay, 'child') for overlay in overlays)
    else:
        if 'child' in node or 'children' in node:
            raise InputError(kind + ' is a leaf')
        if kind == 'CardHeader' and 'trailing' in node:
            yield node, 'trailing'


def children(node):
    return [owner[key] for owner, key in child_slots(node)]


def check_graph(nodes):
    if not isinstance(nodes, list) or not 1 <= len(nodes) <= LIMIT:
        raise InputError(f'Expected 1–{LIMIT} components')
    by_id = {}
    for node in nodes:
        if not isinstance(node, dict) or not isinstance(node.get('component'), str) or node['component'] not in COMPONENTS:
            raise InputError('Unsupported component in graph: ' + str(node.get('id')) + '/' + str(node.get('component')) if isinstance(node, dict) else 'Component must be an object')
        ident = node.get('id')
        if not isinstance(ident, str) or not ident or ident in by_id:
            raise InputError('Missing or duplicate component ID: ' + str(ident))
        if 'catalogId' in node:
            raise InputError('Component catalog overrides are not supported')
        by_id[ident] = node
    visited = set()
    owners = {}
    for parent in nodes:
        for index, child in enumerate(children(parent)):
            if not isinstance(child, str):
                raise InputError('Component references must be string IDs')
            owner = parent['id'] + ':' + str(index)
            if child in owners:
                raise InputError('Multiple ownership at ' + child + ': ' + owners[child] + ' and ' + owner
                                 + '; each node has exactly one parent, including Button label nodes')
            owners[child] = owner
    def visit(ident, depth):
        if not isinstance(ident, str) or ident not in by_id:
            raise InputError('Dangling component reference: ' + str(ident))
        if ident in visited:
            raise InputError('Cycle or multiple ownership at: ' + ident)
        if depth > MAX_COMPONENT_DEPTH:
            raise InputError(f'Component depth exceeds {MAX_COMPONENT_DEPTH}')
        visited.add(ident)
        for child in children(by_id[ident]):
            visit(child, depth + 1)
    visit('root', 0)
    if len(visited) != len(nodes):
        raise InputError('Unreachable components: ' + ', '.join(sorted(set(by_id) - visited)))
    parents = {c: n['component'] for n in nodes for c in children(n)}
    for n in nodes:
        if 'weight' in n and parents.get(n['id']) not in ('Row', 'Column'):
            raise InputError(n['id'] + ': weight requires a direct Row/Column parent')


def extract(messages, host):
    nodes, models, creates = [], [], []
    if not isinstance(messages, list) or not messages:
        raise InputError('Expected a nonempty message array')
    for m in messages:
        if not isinstance(m, dict) or m.get('version') != 'v1.0':
            raise InputError('Each message needs version v1.0')
        ops = set(m) - {'version'}
        if len(ops) != 1 or not ops <= {'createSurface', 'updateComponents', 'updateDataModel'}:
            raise InputError('Expected one supported creation operation per message')
        op = next(iter(ops)); body = m[op]
        if not isinstance(body, dict) or body.get('surfaceId') != host['surfaceId']:
            raise InputError('Host surface identity mismatch')
        if op == 'createSurface':
            if 'sendDataModel' in body and body['sendDataModel'] is not False:
                raise InputError('Host does not authorize sending the entire data model as message metadata')
            creates.append(body)
            if body.get('catalogId') != CATALOG:
                raise InputError('Host catalog mismatch')
            if 'dataModel' in body:
                models.append(body['dataModel'])
            if not isinstance(body.get('components',[]),list):
                raise InputError('Components must be an array')
            nodes.extend(body.get('components', []))
        elif op == 'updateDataModel':
            if body.get('path', '/') != '/':
                raise InputError('Initialize a new card at the root path')
            models.append(body.get('value'))
        else:
            if not isinstance(body.get('components'),list):
                raise InputError('Components must be an array')
            nodes.extend(body.get('components', []))
    if len(creates) != 1 or len(models) != 1 or not isinstance(models[0], dict):
        raise InputError('Create exactly one surface with one complete data model')
    model = models[0]
    if set(model) != set(host['initialData']):
        raise InputError('Data model root set differs from host')
    for key in set(model) - {'view'}:
        if canonical(model.get(key)) != canonical(host['initialData'].get(key)):
            raise InputError('Host-owned data root changed: ' + key)
    check_graph(nodes)
    return nodes, model


def resolve(model, path):
    if not isinstance(path, str) or not path.startswith('/'):
        raise InputError('Use an absolute data path')
    value = model
    for part in path[1:].split('/'):
        part = part.replace('~1', '/').replace('~0', '~')
        if isinstance(value, dict) and part in value:
            value = value[part]
        elif isinstance(value,list) and re.fullmatch(r'0|[1-9][0-9]*',part) and int(part)<len(value):
            value=value[int(part)]
        else:
            raise InputError('Unknown data path: ' + path)
    return value


def audit_display(value, model):
    audit_value(value)
    for path in paths(value):
        resolve(model, path)


def audit_table(data, model, ident):
    if isinstance(data, dict) and set(data) == {'path'}:
        data = resolve(model, data['path'])
    columns = data.get('meta') if isinstance(data, dict) else None
    if isinstance(columns, list) and any(
            isinstance(col, dict) and isinstance(col.get('type'), str) and
            col['type'].lower() not in ('text', 'tag', 'string') for col in columns):
        raise InputError(ident + ': only display-only Table cells are supported')
    rows = data.get('data') if isinstance(data, dict) else None
    if not isinstance(rows, list):
        audit_display(data, model)
        return
    audit_display({key: value for key, value in data.items() if key != 'data'}, model)
    for row in rows:
        if not isinstance(row, dict):
            audit_display(row, model)
            continue
        if row.keys() & PROTOTYPE_KEYS:
            raise InputError(ident + ': prototype keys are outside the Table profile')
        # A row's keys identify business columns. Only the cell values can
        # contain a native resource or expression.
        for cell in row.values():
            audit_display(cell, model)


def finish(messages, host, changes):
    nodes, model = extract(messages, host)
    seen = set(); action_count = 0; warnings = []
    by_path = {v: k for k, v in host['fieldRoles'].items()}
    for n in nodes:
        kind = n['component']; ident = n['id']
        if kind == 'Link':
            raise InputError(ident + ': navigation requires a separately authorized route')
        display = {key: value for key, value in n.items() if key != 'action'}
        if kind == 'Table':
            audit_table(display.pop('data', None), model, ident)
        audit_display(display, model)
        if kind == 'CardHeader' and set(n) & {'icon', 'darkIcon'}:
            raise InputError(ident + ': CardHeader image URLs require direct A2UI authoring')
        icon_props = {'name'} if kind == 'Icon' else {'icon', 'darkIcon'} if kind == 'CollapsiblePanel' else set()
        if icon_props & n.keys():
            for prop in sorted(icon_props):
                if prop not in n:
                    continue
                icon = n[prop]
                if isinstance(icon, dict) and set(icon) == {'path'}:
                    if kind == 'Icon' and not icon['path'].startswith('/data/'):
                        raise InputError(ident + ': Icon.name must bind trusted /data values')
                    icon = resolve(model, icon['path'])
                if not isinstance(icon, str) or icon not in offline_icon_names():
                    raise InputError(ident + ': ' + kind + ' icons require registered offline IconNames')
        for markdown in (n.get('fallbackMarkdown'), n.get('content') if kind == 'Markdown' else None):
            if markdown is not None and (not isinstance(markdown, str) or MARKDOWN_NAVIGATION.search(markdown)):
                raise InputError(ident + ': use literal Markdown without navigation or external resources')
        if 'checks' in n and (kind != 'Button' or 'action' not in n):
            raise InputError(ident + ': put host-declared checks on the submitting Button')
        if 'onLinkClick' in n:
            raise InputError(ident + ': text click effects are outside the registered action profile')
        if kind in INPUTS:
            if n.get('disabled'):
                raise InputError(ident + ': use display components for summaries, not disabled input replicas')
            binding = n.get('value')
            path = binding.get('path') if isinstance(binding, dict) else None
            if not isinstance(path,str) or path not in by_path:
                raise InputError(ident + ': editable control must bind one registered field')
            key = by_path[path]
            if key in seen:
                raise InputError(ident + ': duplicate editable control for ' + key)
            seen.add(key); expected = field_recipe(host, key)
            if kind == 'CheckBox' and host['fields'][key]['type'] == 'boolean':
                expected['component'] = 'CheckBox'
                expected['label'] = host['fields'][key]['label']
            for prop in ('min','max'):
                if prop in n and prop not in expected:
                    raise InputError(ident+': undeclared host constraint: '+prop)
            for prop, value in expected.items():
                if prop in ('displayStyle', 'size'):
                    continue
                actual = n.get(prop, {'precision': 0, 'enableDate': True, 'enableTime': False}.get(prop))
                if canonical(actual) != canonical(value):
                    raise InputError(ident + ': registered field property mismatch: ' + prop)
            if kind == 'DateTimeInput' and host.get('runtimeProfile')!='date-binding-20261031':
                warnings.append({'code': 'runtime.date_writeback', 'componentId': ident,
                                 'message': 'Pinned beta.103 translator does not establish date writeback; requires runtime acceptance.'})
            if kind == 'NumberInput':
                warnings.append({'code':'runtime.number_label','componentId':ident,
                                 'message':'Pinned SDK does not display NumberInput.label; author an adjacent visible Text label and verify the rendered result.'})
        if 'action' in n:
            if isinstance(n['action'], dict) and n['action'].get('component') == 'Action':
                raise InputError(ident + ': Action is a component macro, not Button.action; '
                                 'use a standalone Action component or copy the registered native action recipe')
            if not host.get('event') or canonical(n['action']) != canonical({'event': host['event']}):
                raise InputError(ident + ': use the exact registered event and current form binding')
            if kind != 'Button':
                raise InputError(ident + ': this profile submits only through an explicit Button')
            action_count += 1
            checks = n.setdefault('checks', [])
            if not isinstance(checks, list):
                raise InputError(ident + ': checks must be an array')
            expected_checks = required_checks(host)
            allowed = {canonical(c) for c in expected_checks}
            if any(canonical(c) not in allowed for c in checks):
                raise InputError(ident + ': submit checks must match host-declared constraints')
            for check in expected_checks:
                if check not in checks:
                    checks.append(check)
                    changes.append({'kind': 'host-submit-check', 'componentId': ident, 'check': check})
        for prop in ('text', 'content', 'value'):
            value = n.get(prop)
            if isinstance(value, dict) and set(value) == {'path'}:
                resolved = resolve(model, value['path'])
                if kind in ('Text', 'Tag') and not isinstance(resolved, str):
                    raise InputError(ident + ': display text must bind a string; format scalars and project arrays explicitly')
        if kind == 'Text' and isinstance(n.get('text'), str) and 'maxLine' not in n:
            n['maxLine'] = max(3, len(n['text']) + 1)
            changes.append({'kind': 'readable-text-default', 'componentId': ident, 'maxLine': n['maxLine']})
        if kind == 'Text' and isinstance(n.get('text'), dict) and 'maxLine' not in n:
            warnings.append({'code': 'layout.dynamic_text_lines', 'componentId': ident,
                             'message': 'Choose an explicit maxLine appropriate for dynamic content.'})
    if set(host['fields']) != seen:
        raise InputError('Missing editable fields: ' + ', '.join(sorted(set(host['fields']) - seen)))
    if host['fields'] and not action_count:
        raise InputError('Registered fields require a continuation Button')
    if action_count > 1:
        raise InputError('Use exactly one registered continuation Button')
    return warnings
