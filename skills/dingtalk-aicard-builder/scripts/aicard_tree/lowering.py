"""Shared graph lowering and native host-contract enforcement."""
import copy

from . import ROUTE
from .charts import normalize_charts
from .contracts import CATALOG, COMPONENTS, LIMIT, LIST, MAX_COMPONENT_DEPTH, SINGLE, extract, finish
from .core import InputError, digest, wrap_components
from .layout_fidelity import SHARED_PROFILE, audit_graph, shared_components, visible_field_labels


def flatten(tree, changes, source_map, expand=None):
    nodes = []
    def visit(value, pointer='', depth=0):
        if depth > MAX_COMPONENT_DEPTH or len(nodes) >= LIMIT:
            raise InputError(pointer + f': component/depth limit exceeded ({LIMIT} nodes, {MAX_COMPONENT_DEPTH} edges)')
        if isinstance(value, str):
            value = {'component': 'Text', 'text': value}
            changes.append({'kind': 'text-leaf', 'pointer': pointer})
        if not isinstance(value, dict) or any(k in value for k in ('id', 'catalogId')):
            raise InputError(pointer + ': nested sources cannot author IDs/catalog overrides')
        node = expand(value, changes) if expand else copy.deepcopy(value)
        single_pointer=pointer+'/child';synthetic_wrapper=False
        synthetic_action = value.get('component') == 'Action' and 'child' not in value
        if synthetic_action:
            single_pointer = pointer + ('/label' if 'label' in value else '')
        kind = node.get('component')
        if kind == 'Link' and kind not in COMPONENTS:
            raise InputError(pointer + ': navigation requires a separately authorized route')
        if not isinstance(kind, str) or kind not in COMPONENTS:
            raise InputError(pointer + ': unsupported component: ' + str(kind))
        if kind in SINGLE and 'children' in node:
            if 'child' in node or not isinstance(node['children'], list) or not node['children']:
                raise InputError(pointer + ': conflicting or empty single-slot children')
            cs = node.pop('children')
            node['child'] = cs[0] if len(cs) == 1 else {'component': 'Column', 'children': cs}
            single_pointer=pointer+'/children/0' if len(cs)==1 else pointer
            synthetic_wrapper=len(cs)>1
            changes.append({'kind': 'single-slot-wrap', 'pointer': pointer, **({'effect': 'normalized'} if expand else {})})
        ident = 'root' if not nodes else 'n' + str(len(nodes))
        node['id'] = ident; nodes.append(node); source_map[ident] = pointer
        if kind in LIST:
            if ROUTE == 'tree' and isinstance(node.get('children'), dict):
                raise InputError(pointer + '/children: dynamic child templates require direct A2UI authoring')
            if 'child' in node or not isinstance(node.get('children'), list):
                raise InputError(pointer + ': container requires children')
            node['children'] = [visit(c, pointer + '/children/' + str(i), depth+1) for i,c in enumerate(node['children'])]
        elif kind in SINGLE:
            node['child'] = visit(node.get('child'), single_pointer, depth+1)
            if synthetic_action:
                changes.append({'kind': 'generated-action-child', 'componentId': node['child'], 'sourcePointer': single_pointer})
            if synthetic_wrapper:
                changes.append({'kind':'synthetic-wrapper','componentId':node['child'],'sourcePointer':pointer})
        elif kind == 'Tabs':
            if 'child' in node or 'children' in node or not isinstance(node.get('tabs'), list) or not node['tabs']:
                raise InputError(pointer + ': Tabs requires tabs with nested children')
            tabs = []
            for i, t in enumerate(node['tabs']):
                if not isinstance(t, dict) or 'child' not in t:
                    raise InputError(pointer + ': tab requires child')
                tabs.append({**t, 'child': visit(t['child'], pointer + '/tabs/' + str(i) + '/child', depth+1)})
            node['tabs'] = tabs
        elif kind == 'Stack':
            if 'children' in node:
                raise InputError(pointer + ': Stack requires a base child, not children')
            node['child'] = visit(node.get('child'), pointer + '/child', depth+1)
            if 'overlays' in node:
                overlays = node['overlays']
                if not isinstance(overlays, list):
                    raise InputError(pointer + '/overlays: expected an array')
                for i, overlay in enumerate(overlays):
                    location = pointer + '/overlays/' + str(i) + '/child'
                    if not isinstance(overlay, dict) or 'child' not in overlay:
                        raise InputError(location + ': overlay requires a child')
                    if set(overlay) != {'child', 'position'}:
                        raise InputError(location + ': overlay accepts only child and position')
                    overlay['child'] = visit(overlay['child'], location, depth+1)
        elif 'children' in node or 'child' in node:
            raise InputError(pointer + ': leaf cannot contain components')
        elif kind == 'CardHeader' and 'trailing' in node:
            node['trailing'] = visit(node['trailing'], pointer + '/trailing', depth+1)
        return ident
    visit(tree)
    return nodes



def lower_tree(tree, host, changes, source_map, expand=None):
    nodes = flatten(tree, changes, source_map, expand)
    messages = wrap_components(nodes, {'surfaceId': host['surfaceId'], 'dataModel': host['initialData']}, CATALOG)
    extract(messages, host)
    shared_components(messages, changes)
    audit_graph(messages)
    messages, chart_changes = normalize_charts(messages)
    changes.extend(chart_changes)
    finish(messages, host, changes)
    visible_field_labels(messages, host, changes)
    for change in changes:
        if change['kind'] == 'host-visible-field-label':
            pointer = source_map.get(change['componentId'], '')
            source_map[change['labelId']] = pointer
            source_map[change['wrapperId']] = pointer
    warnings = finish(messages, host, changes)
    return messages, {'layoutProfile': SHARED_PROFILE, 'hostSha256': digest(host),
                      'outputSha256': digest(messages), 'changes': changes, 'sourceMap': source_map,
                      'warnings': warnings}
