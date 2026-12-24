"""Host-owned session and lossless native journal import."""
from copy import deepcopy

from .core import InputError, digest
from .data_patch import PROTOCOL, WEB_RECORD, overlaps, patch, pointer
from .identity import KEY
from .update_validation import active_ids, message, validate_graph, validate_policy, validate_wire

SESSION = 'aicard-session/v1'
PENDING_CREATE = 'aicard-pending-create/v1'
TARGET_FIELDS = {'profile', 'tenant', 'target', 'bizId', 'surfaceId', 'runtime'}


def state_digest(session):
    return digest(session)


def validate_target(target, *, allow_pending=False):
    shapes = [TARGET_FIELDS]
    if allow_pending:
        shapes.append(TARGET_FIELDS - {'bizId'})
    if (not isinstance(target, dict) or set(target) not in shapes
            or any(not isinstance(x, str) or not x.strip() for x in target.values())
            or target['runtime'] not in (PROTOCOL, WEB_RECORD)):
        raise InputError('Expected trusted delivery identity and supported runtime')


def new_surface():
    return {'create': None, 'model': {}, 'nodes': {}, 'deleted': False}


def fold(native, wire, target, *, replay=False):
    op = next(key for key in wire if key != 'version')
    payload = wire[op]
    if payload['surfaceId'] != target['surfaceId']:
        raise InputError('Native operation addresses a different surface')
    if op == 'createSurface':
        if native['create'] is not None:
            raise InputError('Surface creation cannot be repeated in a session')
        # The immutable journal owns inline initialization. Current data and
        # components have their own slots and must not linger in the header.
        native['create'] = {k: deepcopy(v) for k, v in payload.items() if k not in ('components', 'dataModel')}
        native['model'] = deepcopy(payload.get('dataModel', {}))
    elif native['create'] is None or native['deleted']:
        raise InputError('Native operation requires an active surface')
    if op in ('createSurface', 'updateComponents'):
        batch = payload.get('components', [])
        ids = [node['id'] for node in batch]
        if len(set(ids)) != len(ids):
            raise InputError('Component operation contains duplicate IDs')
        native['nodes'].update({node['id']: deepcopy(node) for node in batch})
    elif op == 'updateDataModel':
        native['model'] = patch(native['model'], payload.get('path', '/'), payload['value'],
                                target['runtime'], root=True, replay=replay)
    elif op == 'deleteSurface':
        native['deleted'] = True


def snapshot(native):
    create = deepcopy(native['create'])
    create.pop('components', None)
    create.pop('dataModel', None)
    surface = create['surfaceId']
    wire = [{'version': 'v1.0', 'createSurface': create},
            message('updateDataModel', surface, path='/', value=deepcopy(native['model']))]
    if native['nodes']:
        wire.append(message('updateComponents', surface, components=deepcopy(list(native['nodes'].values()))))
    if native['deleted']:
        wire.append(message('deleteSurface', surface))
    return wire


def import_session(request, package, *, pending=False, strict_effects=False):
    if not isinstance(request, dict) or set(request) - {
            'schema', 'sessionRef', 'target', 'policy', 'messages', 'history', 'frameEnds',
            'hostCreated', 'keys', 'revision'}:
        raise InputError('Invalid session import request')
    if request.get('schema') != 'aicard-session-import/v1':
        raise InputError('Unsupported session import version')
    ref, target = request.get('sessionRef'), request.get('target')
    if not isinstance(ref, str) or not KEY.fullmatch(ref):
        raise InputError('Invalid session reference')
    validate_target(target, allow_pending=pending)
    if pending and 'bizId' in target:
        raise InputError('A pending create must leave bizId unassigned')
    policy = request.get('policy')
    validate_policy(policy)
    messages = request.get('messages', [])
    if not isinstance(messages, list):
        raise InputError('Native import must contain an ordered message array')
    if messages:
        validate_wire(messages)
    native = new_surface()
    host_created = request.get('hostCreated')
    if host_created is not None:
        if (not isinstance(host_created, dict) or set(host_created) - {
                'surfaceId', 'catalogId', 'metadata', 'sendDataModel'}):
            raise InputError('Host-created bootstrap must describe an empty surface')
        record = {'version': 'v1.0', 'createSurface': host_created}
        validate_wire([record])
        fold(native, record, target)
        validate_graph(native, policy, empty=True, strict_effects=strict_effects)
    history = request.get('history', 'snapshot')
    if history not in ('snapshot', 'journal'):
        raise InputError('History must be snapshot or journal')
    frame_ends = request.get('frameEnds', list(range(1, len(messages) + 1)) if history == 'journal' else [])
    if (not isinstance(frame_ends, list) or any(type(i) is not int or i < 1 or i > len(messages) for i in frame_ends)
            or frame_ends != sorted(set(frame_ends))
            or (history == 'journal' and messages and (not frame_ends or frame_ends[-1] != len(messages)))
            or (history == 'snapshot' and frame_ends)):
        raise InputError('Invalid observable journal frame boundaries')
    ends = set(frame_ends)
    for index, wire in enumerate(messages, 1):
        fold(native, wire, target, replay=True)
        if index in ends:
            validate_graph(native, policy, empty=True, strict_effects=strict_effects)
    if native['create'] is None:
        raise InputError('Import requires a native create record or trusted host-created identity')
    validate_graph(native, policy, empty=host_created is not None or history == 'journal',
                   strict_effects=strict_effects)
    revision = request.get('revision', 0)
    if type(revision) is not int or revision < 0:
        raise InputError('Invalid acknowledged revision')
    names = request.get('keys', {})
    if not isinstance(names, dict) or any(
            not isinstance(key, str) or not KEY.fullmatch(key) or not isinstance(cid, str)
            or cid not in native['nodes'] for key, cid in names.items()):
        raise InputError('Invalid explicit import key mapping')
    if len(set(names.values())) != len(names):
        raise InputError('Ambiguous import key mapping')
    used = set(names.values())
    for cid in native['nodes']:
        if cid not in used:
            key = 'import:' + digest(cid)[:24]
            if key in names:
                raise InputError('Import key collision; provide an explicit key mapping')
            names = {**names, key: cid}
    return {'schema': PENDING_CREATE if pending else SESSION, 'sessionRef': ref, 'target': deepcopy(target),
            'package': deepcopy(package), 'revision': revision, 'native': native,
            'original': {'history': history, 'records': deepcopy(messages),
                         'hostCreated': deepcopy(host_created), 'frameEnds': frame_ends},
            'keys': {key: {'id': cid, 'component': native['nodes'][cid]['component']}
                     for key, cid in names.items()}, 'sourceMap': {}, 'layoutSource': None,
            'policySha256': digest(policy),
            **({'formContract': deepcopy(policy['form'])} if 'form' in policy else {})}


def context(session, policy, selected):
    validate_policy(policy)
    validate_graph(session['native'], policy, empty=True)
    keys, nodes = session['keys'], session['native']['nodes']
    active = active_ids(nodes)
    if not isinstance(selected, list) or not all(isinstance(k, str) and k in keys for k in selected):
        raise InputError('Select existing keys for edit context')
    reverse = {entry['id']: key for key, entry in keys.items()}
    from .update_validation import edges
    records, relevant = [], set()
    for key in selected:
        cid = keys[key]['id']
        if cid not in active:
            raise InputError('Selected key is detached')
        node = nodes[cid]
        bindings, pending = set(), [node]
        while pending:
            value = pending.pop()
            if isinstance(value, dict):
                if (set(value) == {'path'} or 'componentId' in value) and isinstance(value.get('path'), str):
                    bindings.add(value['path'])
                pending.extend(value.values())
            elif isinstance(value, list):
                pending.extend(value)
        relevant.update(pointer(path, root=True) for path in bindings if path.startswith('/'))
        records.append({'key': key, 'component': node['component'],
                        'slots': [{'path': list(location), 'key': reverse[target]}
                                  for target, location, _ in edges(node)],
                        'bindings': sorted(bindings),
                        'source': session['sourceMap'].get(cid)})
    from .display_policy import result_text_qualification
    qualification = result_text_qualification(session['native'], policy)
    return {'sessionRef': session['sessionRef'], 'baseRevision': session['revision'],
            'baseDigest': state_digest(session), 'selected': records,
            'runtimeQualification': {name: qualification[name] for name in ('status', 'deliveryEligible')},
            'writablePaths': [path for path, owner in policy['paths'].items() if owner == 'server'
                              and any(overlaps(pointer(path, root=True), part) for part in relevant)]}
