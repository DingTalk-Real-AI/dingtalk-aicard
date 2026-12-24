"""Lower the versioned, schema-driven keyed dialect layout."""
from copy import deepcopy

from . import ROUTE
from .resources import component_slots
from .core import InputError
from .update_validation import MAX_DEPTH, MAX_RETAINED, edges, protocol, slots

LAYOUT = 'aicard-keyed-layout/v1'


def at(container, path):
    for part in path:
        if isinstance(container, list) and isinstance(part, str) and part.isascii() and part.isdigit():
            part = int(part)
        if isinstance(container, list) and type(part) is int and 0 <= part < len(container):
            container = container[part]
        elif isinstance(container, dict) and part in container:
            container = container[part]
        else:
            raise InputError('Child slot requires an explicit null placeholder')
    return container


def assign(container, path, value):
    parent = at(container, path[:-1])
    part = path[-1]
    if isinstance(parent, list) and isinstance(part, str) and part.isascii() and part.isdigit():
        part = int(part)
    parent[part] = value


def pointer_for(path):
    return '/' + '/'.join(str(part).replace('~', '~0').replace('/', '~1') for part in path)


def layout_codec(route):
    """Tree uses native nested objects, including in the standalone markup compiler."""
    if route == 'tree':
        return None
    if route != ROUTE:
        raise InputError('Unsupported keyed layout route')
    from .compiler import keyed
    return keyed


def lower_layout(source, identity, route, *, root=True):
    codec = layout_codec(route)
    if not isinstance(source, dict) or set(source) != {'schema', 'document'} or source['schema'] != LAYOUT:
        raise InputError('Expected a keyed layout document')
    document = source['document']
    positions = {}
    if codec is not None:
        document, positions = codec.parse(document, identity)
    records, mapping = [], {}

    def visit(value, location, depth):
        if depth >= MAX_DEPTH or len(records) >= MAX_RETAINED:
            raise InputError('Keyed layout exceeds the component or depth budget')
        if not isinstance(value, dict) or 'id' in value or not isinstance(value.get('component'), str):
            raise InputError('Expected a keyed nested component, without native ID')
        node = deepcopy(value)
        kind = node['component']
        if kind not in protocol().components or kind == 'Surface':
            raise InputError(f'Unsupported keyed component: {kind}')
        key = identity.authoring_key(node.pop('key', None))
        cid = identity.allocate(key, kind, root=root and depth == 0)
        node['id'] = cid
        records.append(node)
        mapping[cid] = {'key': key, 'dialect': route, 'pointer': pointer_for(location), **positions.get(key, {})}
        for path, mode in component_slots(kind):
            for slot, place in list(slots(node, path)):
                if mode == 'id':
                    assign(node, place, visit(slot, location + place, depth + 1))
                elif isinstance(slot, list):
                    assign(node, place, [visit(child, location + place + (i,), depth + 1)
                                         for i, child in enumerate(slot)])
                elif isinstance(slot, dict) and set(slot) == {'componentId', 'path'}:
                    assign(node, place + ('componentId',),
                           visit(slot['componentId'], location + place + ('componentId',), depth + 1))
                else:
                    raise InputError('Expected a list of nested children or a scoped template child')
        return cid

    visit(document, (), 0)
    return records, mapping


def project(session, route, key=None):
    codec = layout_codec(route)
    reverse = {item['id']: name for name, item in session['keys'].items()}
    nodes = session['native']['nodes']
    start = 'root' if key is None else session['keys'].get(key, {}).get('id')
    if start not in nodes or session['native']['deleted']:
        raise InputError('No editable component for the requested projection')
    seen = set()

    def visit(cid, slot=None):
        if cid in seen:
            raise InputError('Shared template definitions require a native or opaque projection')
        seen.add(cid)
        node = deepcopy(nodes[cid])
        node.pop('id')
        key = reverse[cid]
        children = []
        for child, location, _ in edges(nodes[cid]):
            value = visit(child, location)
            if codec is None:
                assign(node, location, value)
            else:
                assign(node, location, None)
                children.append(value)
        if codec is None:
            return {'key': key, **node}
        kind = node.pop('component')
        return codec.render(kind, key, node, pointer_for(slot) if slot is not None else None, children)

    return {'schema': LAYOUT, 'document': visit(start)}
