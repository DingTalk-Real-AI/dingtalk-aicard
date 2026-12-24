"""Exact, one-operation host grants; never evidence of client draft preservation."""
from copy import deepcopy
import re

from .core import InputError, digest
from .data_patch import MISSING, overlaps, patch, pointer, prefix, read
from .identity import KEY
from .limits import _check_json_limits
from .resources import protocol

BINDING = {'sessionRef', 'baseRevision', 'baseDigest', 'operationId'}
RESET = {'path', 'expectedValueSha256', 'desiredValueSha256'}
MIGRATION = {'key', 'fromComponent', 'toComponent', 'beforeNodeSha256', 'afterNodeSha256'}
FORM = {'beforeContractSha256', 'afterContractSha256'}
SHA256 = re.compile(r'[0-9a-f]{64}\Z')


def validate_transitions(value):
    """Validate the optional policy value, not an author-supplied authorization."""
    _check_json_limits(value)
    if (not isinstance(value, dict) or set(value) - {'form'} != BINDING | {'resets', 'migrations'}
            or type(value['baseRevision']) is not int or value['baseRevision'] < 0):
        raise InputError('Expected exact base-bound host transition fields')
    for name in ('sessionRef', 'operationId'):
        text = value[name]
        if not isinstance(text, str) or not text.strip() or len(text) > 128:
            raise InputError(f'Expected a bounded nonempty transition {name}')

    def hashes(entry, names):
        if any(not isinstance(entry[name], str) or not SHA256.fullmatch(entry[name]) for name in names):
            raise InputError('Transition digests must be lowercase SHA-256 values')

    hashes(value, ('baseDigest',))
    for name, fields, unique in (('resets', RESET, 'path'), ('migrations', MIGRATION, 'key')):
        grants = value[name]
        if not isinstance(grants, list) or len(grants) > 128:
            raise InputError(f'Expected at most 128 transition {name}')
        seen = set()
        for grant in grants:
            if not isinstance(grant, dict) or set(grant) != fields:
                raise InputError(f'Invalid transition {name} grant fields')
            item = grant[unique]
            if name == 'resets':
                parts = pointer(item)
                if any(not part or part in ('*', '**', '-') for part in parts):
                    raise InputError('Draft resets require concrete non-root object paths')
                hashes(grant, ('expectedValueSha256', 'desiredValueSha256'))
            else:
                if not isinstance(item, str) or not KEY.fullmatch(item):
                    raise InputError('Migration requires an exact persistent authoring key')
                if any(not isinstance(grant[field], str) or grant[field] not in protocol().components
                       or grant[field] == 'Surface' for field in ('fromComponent', 'toComponent')):
                    raise InputError('Migration requires exact supported component types')
                hashes(grant, ('beforeNodeSha256', 'afterNodeSha256'))
                if grant['beforeNodeSha256'] == grant['afterNodeSha256']:
                    raise InputError('Migration must change the exact native definition')
            if item in seen:
                raise InputError(f'Duplicate transition {name} grant')
            seen.add(item)
        if name == 'resets':
            paths = [pointer(grant['path']) for grant in grants]
            if any(overlaps(left, right) for i, left in enumerate(paths) for right in paths[i + 1:]):
                raise InputError('Overlapping draft reset grants are not allowed')
    if 'form' in value:
        form = value['form']
        if not isinstance(form, dict) or set(form) != FORM:
            raise InputError('Expected exact previous and new form contract digests')
        hashes(form, FORM)
        if form['beforeContractSha256'] == form['afterContractSha256']:
            raise InputError('Form transition must change the exact contract')


def bind_transitions(session, request, policy):
    """Bind trusted grants to this acknowledged session and semantic operation."""
    from .state import state_digest
    value = policy.get('transitions')
    if value is None and 'transitions' not in policy:
        return {'resets': [], 'migrations': []}
    validate_transitions(value)
    expected = {'sessionRef': session['sessionRef'], 'baseRevision': session['revision'],
                'baseDigest': state_digest(session), 'operationId': request.get('operationId')}
    if any(value[name] != expected[name] or request.get(name) != expected[name] for name in BINDING):
        raise InputError('Host transitions do not match this session, base, and operation')
    if {'deleteSurface', 'revokeKeys'} & set(request):
        raise InputError('Host transitions cannot be combined with deletion or revocation')
    if value['migrations'] and 'layout' not in request:
        raise InputError('Migration grants require an explicit request layout')
    if 'form' in value:
        form = value['form']
        if (form['beforeContractSha256'] != digest(session.get('formContract'))
                or form['afterContractSha256'] != digest(policy.get('form'))):
            raise InputError('Host form transition does not match the exact previous and new contracts')
    return deepcopy(value)


def draft_resets(model, operations, grants, ownership, runtime, ordinary_paths=()):
    """Emit exact overwrites, including acknowledged no-ops that reset live drafts."""
    if not isinstance(operations, list) or len(operations) > 128:
        raise InputError('Expected at most 128 draft resets')
    permissions = [(pointer(path, root=True), owner) for path, owner in ownership.items()]
    allowed = {grant['path']: grant for grant in grants}
    seen, writes = set(), []
    for operation in operations:
        if (not isinstance(operation, dict) or set(operation) != {'path', 'value'}
                or operation['value'] is None):
            raise InputError('Draft reset requires an exact path and non-null desired value')
        path = operation['path']
        parts = pointer(path)
        if path not in allowed or path in seen:
            raise InputError('Draft resets must exactly consume unique host grants')
        seen.add(path)
        if any(overlaps(parts, pointer(other, root=True)) for other in ordinary_paths):
            raise InputError('Draft reset overlaps ordinary data edits or their emitted writes')
        enclosing = [(p, owner) for p, owner in permissions if prefix(p, parts)]
        if (overlaps(parts, ('card', 'flowStatus')) or not enclosing
                or max(enclosing, key=lambda entry: len(entry[0]))[1] != 'user'
                or any(prefix(p, parts) and owner == 'host' for p, owner in permissions)
                or any(len(p) > len(parts) and prefix(parts, p) for p, _ in permissions)):
            raise InputError('Draft reset requires user ownership without protected descendants or flowStatus')
        # No array traversal, missing parents, ancestor replacement, or inferred containers.
        node = model
        for part in parts:
            if not isinstance(node, dict) or part not in node:
                raise InputError('Draft reset requires an existing concrete object property')
            node = node[part]
        before = read(model, parts)
        grant = allowed[path]
        if (before is MISSING or digest(before) != grant['expectedValueSha256']
                or digest(operation['value']) != grant['desiredValueSha256']):
            raise InputError('Draft reset differs from the acknowledged or desired value digest')
        model = patch(model, path, operation['value'], runtime)
        writes.append((path, deepcopy(operation['value'])))
    if seen != set(allowed):
        raise InputError('Unused host draft reset grants')
    return model, writes


def prepare_migrations(session, candidate, grants):
    """Adjust only granted candidate types before Identity.allocate lowers layout."""
    from .update_validation import active_ids
    active = active_ids(session['native']['nodes'])
    result = {}
    for grant in grants:
        key = grant['key']
        entry = session['keys'].get(key)
        node = session['native']['nodes'].get(entry['id']) if entry else None
        if (entry is None or entry['id'] not in active or node is None
                or entry['component'] != grant['fromComponent']
                or node['component'] != grant['fromComponent'] or digest(node) != grant['beforeNodeSha256']):
            raise InputError('Migration does not match an attached acknowledged key and definition')
        candidate['keys'][key]['component'] = grant['toComponent']
        result[entry['id']] = deepcopy(grant)
    return result


def verify_migrations(nodes, mappings, grants):
    """Require every granted definition in the actual layout, with identical ID/key."""
    by_id = {node['id']: node for node in nodes}
    for cid, grant in grants.items():
        node = by_id.get(cid)
        if (node is None or mappings.get(cid, {}).get('key') != grant['key']
                or node['component'] != grant['toComponent'] or digest(node) != grant['afterNodeSha256']):
            raise InputError('Unused or mismatched host migration grant')
    return {cid: deepcopy(by_id[cid]) for cid in grants}
