"""Apply explicit, authorized data writes without compiling layout."""
from copy import deepcopy
import re

from .core import InputError, canonical

PROTOCOL = 'protocol-v1'
WEB_RECORD = 'web-record-v1'
FORBIDDEN = {'__proto__', 'prototype', 'constructor'}
MISSING = object()


def pointer(path, *, root=False):
    if root and path == '/':
        return ()
    if not isinstance(path, str) or not path.startswith('/') or path == '/':
        raise InputError('Expected a non-root absolute JSON pointer')
    parts = path[1:].split('/')
    if any(re.search(r'~(?![01])', part) for part in parts):
        raise InputError('Invalid JSON pointer escape')
    decoded = tuple(part.replace('~1', '/').replace('~0', '~') for part in parts)
    if FORBIDDEN.intersection(decoded):
        raise InputError('Unsafe JSON pointer segment')
    return decoded


def prefix(left, right):
    return right[:len(left)] == left


def overlaps(left, right):
    return prefix(left, right) or prefix(right, left)


def same(left, right):
    return left is not MISSING and right is not MISSING and canonical(left) == canonical(right)


def read(value, parts):
    for part in parts:
        if isinstance(value, dict):
            value = value.get(part, MISSING)
        elif isinstance(value, list) and re.fullmatch(r'0|[1-9][0-9]{0,8}', part):
            index = int(part)
            value = value[index] if index < len(value) else MISSING
        else:
            return MISSING
    return value


def patch(model, path, value, runtime, *, root=False, replay=False):
    parts = pointer(path, root=root)
    if value is None and runtime == WEB_RECORD:
        raise InputError('Explicit null deletion is unqualified for the Web record assembler')
    if not parts:
        if not isinstance(value, dict):
            raise InputError('Root replacement requires an object; root deletion is unqualified')
        return deepcopy(value)
    model = deepcopy(model)
    node = model
    # Historical native messages can address existing array elements. New
    # edits still use the planner's whole-array lowering and ownership checks.
    for offset, part in enumerate(parts):
        if replay and runtime == PROTOCOL and isinstance(node, list):
            if read(node, (part,)) is MISSING:
                raise InputError('Array replay requires an existing canonical index')
            index = int(part)
            if offset == len(parts) - 1:
                if value is None:
                    node.pop(index)
                else:
                    node[index] = deepcopy(value)
                return model
            node = node[index]
            continue
        if offset == len(parts) - 1:
            break
        if not isinstance(node, dict) or part not in node:
            raise InputError('A data write requires existing object parents')
        node = node[part]
    if not isinstance(node, dict):
        raise InputError('Array index and non-object parent writes are unqualified')
    if value is None:
        node.pop(parts[-1], None)
    else:
        node[parts[-1]] = deepcopy(value)
    return model


def edits(model, operations, ownership, runtime):
    if not isinstance(operations, list) or len(operations) > 128:
        raise InputError('Expected at most 128 data edits')
    permissions = [(pointer(path, root=True), owner) for path, owner in ownership.items()]
    permissions.append((('card', 'flowStatus'), 'host'))

    def can_write(parts, owners=('server', 'user')):
        # Explicit edits may overwrite user drafts in the model, as native does;
        # root snapshots stay limited to server state.
        return (any(prefix(p, parts) and owner in owners for p, owner in permissions)
                and not any(overlaps(p, parts) and owner not in owners for p, owner in permissions))

    seen, requests, changes, emitted = [], [], [], []
    for item in operations:
        if not isinstance(item, dict):
            raise InputError('Expected a data edit object')
        path, op = item.get('path'), item.get('op')
        parts = pointer(path, root=True)
        if any(overlaps(parts, previous) for previous in seen):
            raise InputError('Overlapping data edits require an explicit staged plan')
        seen.append(parts)
        if op == 'set' and set(item) == {'op', 'path', 'value'} and item['value'] is not None:
            value = item['value']
        elif op == 'remove' and set(item) == {'op', 'path'}:
            value = None
        else:
            raise InputError('Use explicit set with non-null value or remove without value')
        if not parts and (op != 'set' or not isinstance(value, dict)):
            raise InputError('Root edits require a desired object snapshot; root removal is unqualified')
        requests.append((parts, op, value))

    def emit(parts, value, request_index):
        nonlocal model
        path = '/' + '/'.join(part.replace('~', '~0').replace('/', '~1') for part in parts)
        pointer(path)
        if not can_write(parts):
            raise InputError(f'Data write has no server or user authority or overlaps protected state: {path}')
        if (any(overlaps(parts, previous) for previous in emitted)
                or any(index != request_index and overlaps(parts, logical)
                       for index, logical in enumerate(seen))):
            raise InputError('Overlapping emitted data edits require an explicit staged plan')
        if len(changes) >= 128:
            raise InputError('Expected at most 128 emitted data writes')
        model = patch(model, path, value, runtime)
        emitted.append(parts)
        changes.append((path, deepcopy(value)))

    def lower(parts, op, value, owners=('server', 'user')):
        candidate = deepcopy(model)
        node, replacement = candidate, None
        for position, part in enumerate(parts):
            last = position == len(parts) - 1
            if isinstance(node, dict):
                if last:
                    if op == 'remove':
                        node.pop(part, None)
                    else:
                        node[part] = deepcopy(value)
                    break
                if part not in node:
                    if op == 'remove':
                        return None
                    if replacement is None:
                        replacement = parts[:position + 1]
                    node[part] = {}
                node = node[part]
            elif isinstance(node, list):
                if replacement is None:
                    replacement = parts[:position]
                if not re.fullmatch(r'0|[1-9][0-9]{0,8}', part):
                    raise InputError('Array edits require a canonical numeric index; no append shorthand')
                index = int(part)
                if index > len(node) or (index == len(node) and op != 'set'):
                    raise InputError('Array index is outside the existing list or append position')
                if last:
                    if op == 'remove':
                        node.pop(index)
                    elif index == len(node):
                        node.append(deepcopy(value))
                    else:
                        node[index] = deepcopy(value)
                    break
                if index == len(node):
                    node.append({})
                node = node[index]
            else:
                raise InputError('A data edit cannot traverse a scalar or null parent')
        if same(model, candidate):
            return None
        if replacement is not None:
            return replacement, read(candidate, replacement)
        if op == 'remove' and runtime == WEB_RECORD:
            parent = parts[:-1]
            if not parent or not can_write(parent, owners):
                raise InputError('Remove requires a non-root parent with write authority and no protected state')
            return parent, read(candidate, parent)
        return parts, value

    def root_delta(before, after, parts, request_index):
        if (before is MISSING and after is MISSING) or same(before, after):
            return
        encodable = bool(parts) and parts != ('',)
        if encodable and can_write(parts, ('server',)):
            if after is MISSING:
                write = lower(parts, 'remove', None, ('server',))
                if write is not None:
                    emit(*write, request_index)
            elif after is None:
                raise InputError('A null snapshot property requires an entirely server-owned non-root object replacement')
            else:
                emit(parts, after, request_index)
            return
        if isinstance(before, dict) and isinstance(after, dict):
            for key in dict.fromkeys([*before, *after]):
                root_delta(before.get(key, MISSING), after.get(key, MISSING), parts + (key,), request_index)
            return
        raise InputError('Root snapshot change has no wire-safe server authority or overlaps protected state')

    for index, (parts, op, value) in enumerate(requests):
        if not parts:
            for protected, owner in permissions:
                if owner == 'server':
                    continue
                before, after = read(model, protected), read(value, protected)
                if not ((before is MISSING and after is MISSING) or same(before, after)):
                    raise InputError('Root snapshot changes or omits protected state')
            root_delta(model, value, (), index)
            continue
        if not can_write(parts):
            raise InputError('Data write has no server or user authority or overlaps protected state')
        write = lower(parts, op, value)
        if write is not None:
            emit(*write, index)
    return model, changes
