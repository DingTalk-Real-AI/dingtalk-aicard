"""Plan immutable, base-bound, individually validated native operations."""
from collections import Counter
from copy import deepcopy

from .capability import contrast_report
from .contracts import color_role_diagnostics
from .resources import component_slots
from .core import InputError, canonical, digest
from .data_patch import edits, overlaps, pointer
from .identity import Identity, KEY
from .keyed_layout import at, assign, layout_codec, project, pointer_for
from .resources import identity as package_identity
from .limits import check_document, reusable_json, _check_json_limits
from .state import SESSION, fold, snapshot, state_digest
from .transitions import bind_transitions, draft_resets, prepare_migrations, verify_migrations
from .update_validation import (active_ids, edges, message, protocol, slots, validate_graph, validate_policy,
                                validate_transport, validate_wire, is_writable_control)

PLAN = 'aicard-update-plan/v1'
STAGED = 'aicard-staged-update/v1'
APPROVALS = 'aicard-staged-approvals/v1'


class ObservableOrderError(InputError):
    """A validated final candidate has no safe single-plan wire ordering."""

    def __init__(self, candidate):
        super().__init__('No valid observable update order; stage revision-bound frames, '
                         'for example detach the control, write the data, then insert its replacement')
        self.candidate = deepcopy(candidate)


class FormTransitionError(InputError):
    """An unchanged host policy cannot authorize a live form contract change."""


class StagingRequired(InputError):
    """Structured, non-successful staging or host-authorization result."""

    def __init__(self, report):
        super().__init__(report['reason'])
        self.report = report


def source_route(session, lower, source=None):
    if source is not None:
        return 'html' if isinstance(source.get('document'), str) else 'tree'
    route = getattr(lower, 'route', None)
    if route is not None:
        return route
    routes = {entry.get('dialect') for entry in session['sourceMap'].values()}
    return 'html' if routes == {'html'} else 'tree'


def changed(before, after):
    return canonical(before) != canonical(after)


def protect_controls(before, after, *, migrated=None):
    # Detaching a control discards its draft by intent and is reported in the
    # impact; a mounted control must keep its definition and placement.
    # Migrations pin exact child indexes; ordinary edits may add or reorder siblings.
    exact = bool(migrated)

    def locations(nodes):
        found, pending = {}, [('root', ())]
        while pending:
            cid, parents = pending.pop()
            if cid not in nodes or any(parent[0] == cid for parent in parents):
                continue
            found.setdefault(cid, Counter())[parents] += 1
            pending.extend((child, parents + ((cid, location if exact else location[0], template),))
                           for child, location, template in edges(nodes[cid]))
        return found
    old, new = locations(before), locations(after)
    for cid in old:
        node = before[cid]
        if not is_writable_control(node):
            continue
        if cid not in new:
            continue
        approved = (migrated or {}).get(cid)
        if (old[cid] != new[cid] or
                changed(node, after[cid]) and (approved is None or changed(approved, after[cid]))):
            raise InputError('Control change may discard an unsynchronized client draft; '
                             f'detach it or give it a new key to remount it intentionally: {cid}')


def bound_paths(nodes):
    """Map each mounted writable control to the absolute paths its bindings may touch."""
    found, seen = {}, set()

    def bindings(value, scope, out):
        if isinstance(value, dict):
            path = value.get('path') if set(value) == {'path'} else None
            if isinstance(path, str) and path.startswith('/'):
                out.add(path)
            elif isinstance(path, str) and path != '@index' and scope:
                # Any template item may hold the draft, so cover the whole collection.
                out.add(scope)
            for item in value.values():
                bindings(item, scope, out)
        elif isinstance(value, list):
            for item in value:
                bindings(item, scope, out)

    def visit(cid, scope):
        if (cid, scope) in seen or cid not in nodes:
            return
        seen.add((cid, scope))
        if is_writable_control(nodes[cid]):
            bindings(nodes[cid], scope, found.setdefault(cid, set()))
        for child, _, template in edges(nodes[cid]):
            visit(child, template if isinstance(template, str) and template.startswith('/') else scope)

    if 'root' in nodes:
        visit('root', None)
    return found


def draft_impact(before, after, written):
    """Report draft effects the Web SDK exhibits; these are warnings, not rejections."""
    old, new = active_ids(before['nodes']), active_ids(after['nodes'])
    impact = {}
    discarded = sorted(cid for cid in old - new if is_writable_control(before['nodes'][cid]))
    if discarded:
        impact['discardedDraftIds'] = discarded
    mounted = [paths for cid, paths in bound_paths(after['nodes']).items() if cid in old]
    retained = sorted({path for path in written for paths in mounted for bound in paths
                       if overlaps(pointer(path, root=True), pointer(bound, root=True))})
    if retained:
        impact['retainedDraftPaths'] = retained
    return impact


def record_remounts(session, candidate):
    """Retire the previous native ID of each key remounted under a fresh ID."""
    retired = dict(session.get('retired', {}))
    active = active_ids(candidate['native']['nodes'])
    for key, entry in session['keys'].items():
        current = candidate['keys'][key]
        if current['id'] == entry['id']:
            continue
        if (current['id'] in session['native']['nodes'] or current['id'] in retired
                or entry['id'] in active):
            raise InputError(f'Remounted key must leave its previous control detached: {key}')
        retired[entry['id']] = entry['component']
        candidate['sourceMap'].pop(entry['id'], None)
    if set(retired) & active:
        raise InputError('Retired native IDs cannot be reattached or reused')
    if retired:
        candidate['retired'] = retired


def edit_slots(candidate, operations, lower):
    if not isinstance(operations, list) or len(operations) > 128:
        raise InputError('Expected at most 128 named slot edits')
    nodes, ids = candidate['native']['nodes'], Identity(candidate['keys'])

    def detach(cid):
        parents = [(parent, place, template) for parent in active_ids(nodes)
                   for child, place, template in edges(nodes[parent]) if child == cid]
        if len(parents) != 1:
            raise InputError('Detach or move requires one active, non-root parent')
        parent, place, template = parents[0]
        if template is not None:
            raise InputError('Move or detach template roots through a keyed subtree replacement')
        container = at(nodes[parent], place[:-1])
        if isinstance(container, list):
            container.pop(place[-1])
        else:
            container.pop(place[-1], None)
            # Prune empty optional dictionaries, never list entries or sibling properties.
            for depth in range(len(place) - 1, 0, -1):
                ancestor = at(nodes[parent], place[:depth-1])
                if container or not isinstance(ancestor, dict):
                    break
                ancestor.pop(place[depth-1])
                container = ancestor
        candidate['sourceMap'].pop(parent, None)

    def attach(parent, slot, cid, index):
        place = pointer(slot)
        node = nodes[parent]
        mode = next((kind for path, kind in component_slots(node['component'])
                     if len(path) == len(place) and all(
                         a == b or a == '[]' and b.isascii() and b.isdigit() and str(int(b)) == b
                         for a, b in zip(path, place))), None)
        if mode is None:
            raise InputError('Selected path is not a native child slot')
        if mode == 'list':
            children = at(node, place)
            if not isinstance(children, list):
                raise InputError('Template slots require a keyed subtree replacement')
            index = len(children) if index is None else index
            if type(index) is not int or not 0 <= index <= len(children):
                raise InputError('Slot insertion index is outside the child list')
            children.insert(index, cid)
        else:
            container = node
            for key in place[:-1]:
                if isinstance(container, dict) and key not in container:
                    container[key] = {}
                container = at(container, (key,))
            if index is not None or not isinstance(container, dict) or place[-1] in container:
                raise InputError('Use an empty single child slot or replace its existing subtree')
            assign(node, place, cid)
        candidate['sourceMap'].pop(parent, None)

    for operation in operations:
        if not isinstance(operation, dict):
            raise InputError('Expected a named slot operation')
        op = operation.get('op')
        if op == 'detach' and set(operation) == {'op', 'key'}:
            detach(ids.resolve(operation['key']))
            continue
        if op == 'move':
            arg = 'key'
        elif op == 'insert' and lower is not None:
            arg = 'source'
        else:
            raise InputError('Use insert, move, or detach on a named slot')
        if set(operation) - {'index'} != {'op', 'parent', 'slot', arg}:
            raise InputError('Invalid named slot operation fields')
        parent = ids.resolve(operation['parent'])
        if parent not in active_ids(nodes):
            raise InputError('Slot destination must be attached')
        if op == 'move':
            cid = ids.resolve(operation['key'])
            detach(cid)
        else:
            records, mapping = lower(operation['source'], Identity(candidate['keys']), root=False)
            if any(item['id'] in active_ids(nodes) for item in records):
                raise InputError('Insert cannot replace already attached keys; use move or subtree replacement')
            cid = records[0]['id']
            nodes.update({item['id']: item for item in records})
            candidate['sourceMap'].update(mapping)
        if parent not in active_ids(nodes):
            raise InputError('Cannot move a subtree into itself')
        attach(parent, operation['slot'], cid, operation.get('index'))
    if operations:
        candidate['layoutSource'] = None


def revoked_candidate(session, keys, policy):
    if (not isinstance(keys, list) or not 1 <= len(keys) <= 128
            or any(not isinstance(key, str) for key in keys) or len(set(keys)) != len(keys)):
        raise InputError('Revocation requires unique active subtree keys')
    try:
        validate_graph(session['native'], policy, empty=True)
    except InputError:
        pass
    else:
        raise InputError('Revocation requires a base that fails current host validation')
    def detach(selected):
        result = deepcopy(session)
        edit_slots(result, [{'op': 'detach', 'key': key} for key in selected], None)
        return result

    candidate = detach(keys)
    validate_graph(candidate['native'], policy, empty=True)
    verify_form_transition(session, candidate['native'], policy, revocation=True)
    if len(keys) > 1:
        for key in keys:
            partial = detach([other for other in keys if other != key])
            try:
                validate_graph(partial['native'], policy, empty=True)
                verify_form_transition(session, partial['native'], policy, revocation=True)
            except InputError:
                continue
            raise InputError(f'Revocation contains an unnecessary subtree removal: {key}')
    return candidate


def verify_form_transition(session, native, policy, *, revocation=False, transitions=None):
    old = session.get('formContract')
    new = policy.get('form')
    if old == new or native['deleted']:
        return
    grant = (transitions or {}).get('form')
    if (grant is not None and grant['beforeContractSha256'] == digest(old)
            and grant['afterContractSha256'] == digest(new)):
        return
    if revocation and old is not None:
        active = active_ids(native['nodes'])
        submissions = {cid: entry for cid, entry in old['submissions'].items() if cid in active}
        paths = {path for entry in submissions.values() for path in entry['bindings'].values()}
        retained = {'submissions': submissions, 'fields': {path: old['fields'][path] for path in paths}}
        if new == (retained if submissions else None):
            return
    raise FormTransitionError('Changing a live form contract requires an explicit host migration or revocation')


def active_snapshot(native):
    wire = snapshot(native)
    if not native['deleted'] and native['nodes']:
        active = active_ids(native['nodes'])
        wire[-1]['updateComponents']['components'] = [node for node in wire[-1]['updateComponents']['components']
                                                      if node['id'] in active]
    return wire


def validate_color_transition(before, after):
    def roles(native):
        wire = active_snapshot(native)
        locations = {node['id']: '/components/' + node['id'] for node in native['nodes'].values()}
        if native['deleted']:
            return {}
        return {(item['componentId'], item['original']): item for item in
                color_role_diagnostics(wire, locations, 'native-component-id')}

    old, new = roles(before), roles(after)
    introduced = next((item for key, item in new.items() if key not in old), None)
    if introduced:
        raise InputError('COLOR_ROLE_MISMATCH: ' + introduced['reason'])


def frame_quality(native, initial):
    report = contrast_report(active_snapshot(native))
    previous = {(item['surfaceId'], item['id'], item['threshold']): item['contrast'] for item in initial['findings']}
    historical, introduced = [], []
    for item in report['findings']:
        key = (item['surfaceId'], item['id'], item['threshold'])
        (historical if previous.get(key, float('inf')) <= item['contrast'] else introduced).append(item)
    prior_unmeasured = {canonical(item) for item in initial['unmeasured']}
    return {**report, 'historicalFindings': historical, 'introducedFindings': introduced,
            'introducedUnmeasured': [item for item in report['unmeasured'] if canonical(item) not in prior_unmeasured]}


def validate_request(session, request, policy):
    """Check exact request identity before any compilation or staging attempt."""
    check_document(request, 'update')
    if session.get('schema') != SESSION:
        raise InputError('Updates require an acknowledged card session')
    if not isinstance(request, dict) or set(request) - {
            'schema', 'sessionRef', 'baseRevision', 'baseDigest', 'operationId',
            'dataEdits', 'draftResets', 'resetControls', 'propertyEdits', 'slotEdits', 'layout', 'deleteSurface', 'revokeKeys'} or request.get('schema') != PLAN:
        raise InputError('Invalid update request version or fields')
    if (session['sessionRef'] != request.get('sessionRef')
            or type(request.get('baseRevision')) is not int
            or session['revision'] != request['baseRevision']
            or state_digest(session) != request.get('baseDigest')):
        raise InputError('Update does not match the acknowledged session revision and digest')
    operation = request.get('operationId')
    if not isinstance(operation, str) or not operation.strip() or len(operation) > 128:
        raise InputError('Expected a bounded nonempty operation ID')
    validate_policy(policy)
    bind_transitions(session, request, policy)


def reset_request(session, request, policy, lower):
    """Compile deliberate re-key resets; no mounted-draft overwrite is inferred."""
    if 'resetControls' not in request:
        return request, []
    operations = request['resetControls']
    if not isinstance(operations, list) or len(operations) > 128:
        raise InputError('Expected at most 128 resetControls')
    if set(request) & {'layout', 'slotEdits', 'propertyEdits', 'draftResets', 'deleteSurface', 'revokeKeys'} or 'transitions' in policy:
        raise InputError('resetControls cannot be combined with structural edits or host transitions')
    if not isinstance(request.get('dataEdits', []), list):
        raise InputError('Expected data edits as an array')
    result = deepcopy(request)
    result.pop('resetControls')
    result.setdefault('dataEdits', [])
    slots, writes, seen = [], [], set()
    for operation in operations:
        if not isinstance(operation, dict) or set(operation) != {'key', 'newKey', 'path', 'value'}:
            raise InputError('resetControls requires exact key, newKey, path and value fields')
        key, fresh, path, value = (operation[name] for name in ('key', 'newKey', 'path', 'value'))
        if (not isinstance(key, str) or key in seen or not isinstance(fresh, str)
                or not KEY.fullmatch(fresh) or fresh in session['keys'] or fresh in seen or value is None):
            raise InputError('resetControls requires unique active keys and fresh persistent replacement keys')
        cid = Identity(session['keys']).resolve(key)
        node = session['native']['nodes'][cid]
        if (cid == 'root' or cid not in active_ids(session['native']['nodes'])
                or not is_writable_control(node) or node.get('value') != {'path': path}):
            raise InputError('resetControls must name an active non-root writable control and its exact value binding')
        current = session['native']['model']
        for part in pointer(path):
            if not isinstance(current, dict) or part not in current:
                raise InputError('resetControls requires an existing concrete object property')
            current = current[part]
        if lower is None:
            raise InputError('resetControls requires a dialect frontend')
        parent, slot, index = control_slot(session, cid)
        source = project(session, 'tree', key)
        source['document']['key'] = fresh
        codec = layout_codec(source_route(session, lower))
        if codec is not None:
            source['document'] = codec.html_fragment(source['document'])
        slots.extend([{'op': 'detach', 'key': key},
                      {'op': 'insert', 'parent': parent, 'slot': slot, 'source': source,
                       **({'index': index} if index is not None else {})}])
        result['dataEdits'].append({'op': 'set', 'path': path, 'value': deepcopy(value)})
        writes.append((path, deepcopy(value)))
        seen.update((key, fresh))
    if slots:
        result['slotEdits'] = slots
    return result, writes


def control_slot(session, cid):
    parents = [(parent, place, template) for parent in active_ids(session['native']['nodes'])
               for child, place, template in edges(session['native']['nodes'][parent]) if child == cid]
    if cid == 'root' or len(parents) != 1 or parents[0][2] is not None:
        raise InputError('Staging requires one active non-root, non-template parent')
    parent, place, _ = parents[0]
    container = at(session['native']['nodes'][parent], place[:-1])
    reverse = {entry['id']: key for key, entry in session['keys'].items()}
    return (reverse[parent], pointer_for(place[:-1] if isinstance(container, list) else place),
            place[-1] if isinstance(container, list) else None)


def plan_update(session, request, policy, lower=None):
    validate_request(session, request, policy)
    request, control_writes = reset_request(session, request, policy, lower)
    operation = request['operationId']
    transitions = bind_transitions(session, request, policy)
    base = session['native']
    if base['deleted']:
        raise InputError('Cannot update a deleted surface')
    surface = session['target']['surfaceId']
    runtime = session['target']['runtime']
    editing = {'dataEdits', 'draftResets', 'propertyEdits', 'slotEdits', 'layout'}
    revocation = 'revokeKeys' in request
    if revocation:
        if set(request) & (editing | {'deleteSurface'}):
            raise InputError('Revocation cannot be combined with other edits')
        candidate = revoked_candidate(session, request['revokeKeys'], policy)
    else:
        candidate = deepcopy(session)
        if 'deleteSurface' not in request:
            verify_form_transition(session, base, policy, transitions=transitions)
            base_policy = policy
            if 'form' in transitions:
                # Only the exact authorized old form differs; all current effect grants still apply.
                base_policy = {name: value for name, value in policy.items() if name != 'form'}
                if session.get('formContract') is not None:
                    base_policy['form'] = session['formContract']
            validate_graph(base, base_policy, empty=True)
    native = candidate['native']
    nodes = native['nodes']
    delta = []
    observable = []
    quality = []
    initial_quality = contrast_report(active_snapshot(base))
    if 'deleteSurface' in request:
        if (not policy.get('allowDelete') or set(request) & editing
                or request['deleteSurface'] != surface):
            raise InputError('Surface deletion requires host permission and separate intent naming the trusted surface')
        delta = [message('deleteSurface', surface)]
        fold(native, delta[0], session['target'])
        observable.append(digest(native))
        quality.append(frame_quality(native, initial_quality))
    else:
        data_edits = request.get('dataEdits', [])
        native['model'], writes = edits(base['model'], data_edits, policy['paths'], runtime)
        for path, value in control_writes:
            emitted = [(p, v) for p, v in writes if overlaps(pointer(path), pointer(p, root=True))]
            if emitted and changed(emitted, [(path, value)]):
                raise InputError('resetControls requires an exact write, not an ancestor replacement')
            if not emitted:
                writes.append((path, value))
        native['model'], resets = draft_resets(
            native['model'], request.get('draftResets', []), transitions['resets'], policy['paths'], runtime,
            [edit['path'] for edit in data_edits] + [path for path, _ in writes])
        writes.extend(resets)
        if len(writes) > 128:
            raise InputError('Expected at most 128 combined data writes and draft resets')
        migrations = prepare_migrations(session, candidate, transitions['migrations'])
        migrated = {}
        if 'layout' in request:
            if lower is None:
                raise InputError('Layout edits require a dialect frontend')
            source = request['layout']
            is_subtree = isinstance(source, dict) and set(source) == {'key', 'source'}
            if is_subtree:
                ident = Identity(candidate['keys']).resolve(source['key'])
                if ident not in active_ids(nodes):
                    raise InputError('Subtree replacement requires an attached key')
                layout, mappings = lower(source['source'], Identity(candidate['keys']), root=ident == 'root')
                if layout[0]['id'] != ident:
                    # A new key or writable type remounts the subtree; repoint its one parent reference.
                    parents = [(parent, place) for parent in active_ids(nodes)
                               for child, place, _ in edges(nodes[parent]) if child == ident]
                    if ident == 'root' or len(parents) != 1 or layout[0]['id'] in active_ids(nodes):
                        raise InputError('A remounted subtree requires one active, non-root parent and an unattached new key')
                    parent, place = parents[0]
                    assign(nodes[parent], place, layout[0]['id'])
                    candidate['sourceMap'].pop(parent, None)
            else:
                layout, mappings = lower(source, Identity(candidate['keys']))
            migrated = verify_migrations(layout, mappings, migrations)
            nodes.update({node['id']: node for node in layout})
            candidate['sourceMap'].update(mappings)
            candidate['layoutSource'] = deepcopy(source)
        edit_slots(candidate, request.get('slotEdits', []), lower)
        properties = request.get('propertyEdits', [])
        if not isinstance(properties, list) or len(properties) > 128:
            raise InputError('Expected at most 128 property edits')
        touched = set()
        active = active_ids(nodes)
        for edit in properties:
            if not isinstance(edit, dict) or set(edit) - {'key', 'setProperties', 'unsetProperties'}:
                raise InputError('Invalid component property edit')
            cid = Identity(candidate['keys']).resolve(edit.get('key'))
            if cid not in active or cid in touched:
                raise InputError('Property edit targets a detached or duplicate component')
            touched.add(cid)
            sets, unsets = edit.get('setProperties', {}), edit.get('unsetProperties', [])
            if (not isinstance(sets, dict) or not isinstance(unsets, list)
                    or not all(isinstance(item, str) for item in unsets)
                    or len(set(unsets)) != len(unsets) or set(sets) & set(unsets)
                    or {'id', 'component', 'catalogId', 'key'} & (set(sets) | set(unsets))):
                raise InputError('Property sets/unsets overlap, change identity, or have an invalid shape')
            props = nodes[cid]
            # Property edits replace whole property values; child topology is dialect-owned.
            if any((path[0] in sets or path[0] in unsets) and
                   (any(slots(props, path)) or any(slots(sets, path)))
                   for path, _ in component_slots(props['component'])):
                raise InputError('Use keyed layout edits to change component references')
            for key in set(sets) | set(unsets):
                old = props.get(key)
                if isinstance(old, dict) and set(old) == {'path'} and old != sets.get(key):
                    raise InputError('A bound property requires an explicit layout edit to change its binding')
            props.update(deepcopy(sets))
            for key in unsets:
                props.pop(key, None)
            if changed(base['nodes'].get(cid), props):
                candidate['sourceMap'].pop(cid, None)
                candidate['layoutSource'] = None
        for cid, definition in migrated.items():
            if cid not in active_ids(nodes) or changed(definition, nodes[cid]):
                raise InputError('Other edits cannot detach or modify an exact migrated definition')
        record_remounts(session, candidate)
        records = [item for cid, item in nodes.items() if changed(base['nodes'].get(cid), item)]
        components = message('updateComponents', surface, components=records) if records else None
        pending = [message('updateDataModel', surface, path=path, value=value) for path, value in writes]
        if components is not None:
            pending.append(components)
        if pending:
            validate_wire(pending, outbound=True)
            validate_transport(pending, session['target'])
        validate_graph(native, policy, empty=True)
        validate_color_transition(base, native)
        if records:
            protect_controls(base['nodes'], nodes, migrated=migrated)
        frame = deepcopy(base)
        # Try dependency-safe writes before definitions, then deferred writes
        # after consumers are detached. Preserve the order of data writes.
        while pending:
            options = [0]
            if components is not None and pending[-1] is components and len(pending) > 1:
                options.append(len(pending) - 1)
            for index in options:
                item = pending[index]
                try:
                    trial = deepcopy(frame)
                    fold(trial, item, session['target'])
                    validate_graph(trial, policy, empty=True)
                    validate_color_transition(frame, trial)
                except InputError:
                    continue
                frame = trial
                delta.append(pending.pop(index))
                observable.append(digest(frame))
                quality.append(frame_quality(frame, initial_quality))
                break
            else:
                raise ObservableOrderError(candidate)
        if changed(frame, native):
            raise InputError('Wire replay differs from the intended materialized state')
    if 'form' in transitions and not delta:
        raise InputError('Unused host form transition; a no-op cannot adopt a changed live contract')
    if delta:
        validate_wire(delta, outbound=True)
        candidate['revision'] += 1
        candidate['policySha256'] = digest(policy)
        if 'form' in policy:
            candidate['formContract'] = deepcopy(policy['form'])
        else:
            candidate.pop('formContract', None)
    else:
        candidate = deepcopy(session)
    # The same admission check applies to one-shot, staged and streamed frames.
    reusable_json(candidate, 'session')
    artifact = {'schema': PLAN, 'operationId': operation, 'sessionRef': session['sessionRef'],
                'target': deepcopy(session['target']), 'baseRevision': session['revision'],
                'baseDigest': state_digest(session), 'policySha256': digest(policy),
                'delta': delta, 'deltaSha256': digest(delta), 'candidate': candidate,
                'candidateSha256': state_digest(candidate), 'nativeSnapshot': snapshot(candidate['native']),
                'observableNativeSha256': observable, 'quality': quality,
                'impact': {'changedDefinitions': [node['id'] for item in delta
                                                  for node in item.get('updateComponents', {}).get('components', [])],
                           'writtenPaths': [item['updateDataModel']['path'] for item in delta if 'updateDataModel' in item],
                           'detachedIds': sorted(active_ids(base['nodes']) - active_ids(candidate['native']['nodes'])),
                           'deletedSurface': candidate['native']['deleted']}}
    if not candidate['native']['deleted']:
        artifact['impact'].update(draft_impact(base, candidate['native'], artifact['impact']['writtenPaths']))
    if revocation:
        artifact['revokeKeys'] = deepcopy(request['revokeKeys'])
    if 'transitions' in policy:
        artifact['transitions'] = deepcopy(transitions)
        artifact['impact']['intentionalResetPaths'] = [grant['path'] for grant in transitions['resets']]
        artifact['impact']['migratedKeys'] = [grant['key'] for grant in transitions['migrations']]
        artifact['transitionRuntime'] = {
            'status': 'unqualified', 'clientVerified': False, 'draftPreservationVerified': False,
            'reason': 'Remote writes do not replace a mounted Web SDK control draft, and a same-ID input '
                      'type change can carry a stale draft; give the control a new key to remount it.'}
    from .display_policy import update_result_text_qualification
    artifact['runtimeQualification'] = update_result_text_qualification(base, delta, session['target'], policy)
    artifact['planSha256'] = digest(artifact)
    return artifact


def staged_binding(session, request):
    return {'sessionRef': session['sessionRef'], 'baseRevision': session['revision'],
            'baseDigest': state_digest(session), 'operationId': request['operationId'],
            'intentSha256': digest(request)}


def stage_operation(request, phase):
    # Do not truncate the parent's distinguishing suffix or accept caller-supplied IDs.
    return 'stage-' + digest([request['operationId'], digest(request), phase])[:40] + '-' + phase


def check_approvals(session, request, policy, approvals):
    if approvals is None:
        return
    _check_json_limits(approvals)
    binding = staged_binding(session, request)
    if (not isinstance(approvals, dict) or set(approvals) != {'schema', 'frames', *binding}
            or approvals.get('schema') != APPROVALS
            or any(changed(approvals.get(name), value) for name, value in binding.items())
            or not isinstance(approvals['frames'], list) or len(approvals['frames']) != 3):
        raise InputError('Staged approvals do not match the original session, base, operation and intent')
    first = approvals['frames'][0]
    if (not isinstance(first, dict) or type(first.get('baseRevision')) is not int
            or first['baseRevision'] != session['revision'] or first.get('baseDigest') != state_digest(session)):
        raise InputError('The first staged approval must match the original acknowledged base')
    scope = {name: value for name, value in policy.items() if name not in ('form', 'transitions')}
    for approval, phase in zip(approvals['frames'], ('detach', 'write', 'attach')):
        if (not isinstance(approval, dict) or set(approval) != {
                'phase', 'operationId', 'baseRevision', 'baseDigest', 'requestSha256', 'policy'}
                or approval['phase'] != phase or approval['operationId'] != stage_operation(request, phase)):
            raise InputError('Invalid staged per-frame approval fields or operation ID')
        granted = approval['policy']
        validate_policy(granted)
        if changed(scope, {name: value for name, value in granted.items() if name not in ('form', 'transitions')}):
            raise InputError('Staged approvals cannot broaden or change effect or ownership scope')
        transition = granted.get('transitions', {})
        if transition.get('resets') or transition.get('migrations'):
            raise InputError('Staged approvals cannot rebind reset or migration transitions')
    if changed(approvals['frames'][-1]['policy'].get('form'), policy.get('form')):
        raise InputError('The final frame must retain the original intended host form contract')


def staging_failure(session, request, status, reason, *, frame=None, phase=None, completed=0):
    report = {'schema': STAGED, 'status': status, **staged_binding(session, request),
              'reason': reason, 'clientVerified': False, 'completedPlanningFrames': completed,
              'requiredHostApprovals': []}
    if frame is not None:
        report['requiredHostApprovals'] = [{'phase': phase, 'operationId': frame['operationId'],
                                          'baseRevision': frame['baseRevision'], 'baseDigest': frame['baseDigest'],
                                          'requestSha256': digest(frame), 'request': deepcopy(frame)}]
        report['remainingPhases'] = ['detach', 'write', 'attach'][completed + 1:]
        report['reason'] += '; later frame bases depend on the exact preceding approved policy and candidate'
    elif status == 'authorization-required':
        report['requiredHostApprovals'] = [{'phase': name, 'status': 'sequence-not-computed'}
                                          for name in ('detach', 'write', 'attach')]
    raise StagingRequired(report)


def staged_retype(session, request, candidate, lower):
    """Recognize one leaf retype at the same absolute writable binding and slot."""
    edits_present = set(request) - {'schema', 'sessionRef', 'baseRevision', 'baseDigest', 'operationId'}
    if edits_present != {'layout', 'dataEdits'} or lower is None:
        staging_failure(session, request, 'unsupported', 'Automatic staging supports one same-path leaf retype with dataEdits')
    retyped = [key for key, entry in session['keys'].items()
               if candidate['keys'].get(key) != entry]
    if len(retyped) != 1 or set(candidate['keys']) != set(session['keys']):
        staging_failure(session, request, 'unsupported', 'Automatic staging cannot change unrelated keys or multiple control types')
    key = retyped[0]
    old, new = session['keys'][key], candidate['keys'][key]
    before, after = session['native']['nodes'][old['id']], candidate['native']['nodes'][new['id']]
    path = before.get('value', {}).get('path') if isinstance(before.get('value'), dict) else None
    if (old['id'] == new['id'] or old['component'] == new['component']
            or not (is_writable_control(before) or is_writable_control(after))
            or not isinstance(path, str) or not path.startswith('/') or after.get('value') != {'path': path}
            or list(edges(before)) or list(edges(after))):
        staging_failure(session, request, 'unsupported', 'Automatic staging requires a remounted leaf with the same absolute value binding')
    parent, slot, index = control_slot(session, old['id'])
    parent_id = session['keys'][parent]['id']
    expected_parent = deepcopy(session['native']['nodes'][parent_id])
    place = pointer(slot) + ((index,) if index is not None else ())
    assign(expected_parent, place, new['id'])
    if changed(candidate['native']['nodes'][parent_id], expected_parent):
        staging_failure(session, request, 'unsupported', 'Automatic staging must preserve the original parent slot and index')
    expected_nodes = deepcopy(session['native']['nodes'])
    expected_nodes[parent_id] = expected_parent
    expected_nodes[new['id']] = after
    if changed(expected_nodes, candidate['native']['nodes']):
        staging_failure(session, request, 'unsupported', 'Automatic staging cannot include unrelated component changes')
    layout = request['layout']
    source = layout['source'] if isinstance(layout, dict) and set(layout) == {'key', 'source'} else layout
    replacement = project(candidate, source_route(session, lower, source), key)
    return key, {'op': 'insert', 'parent': parent, 'slot': slot, 'source': replacement,
                 **({'index': index} if index is not None else {})}


def plan_staged_update(session, request, policy, lower=None, *, approvals=None):
    """Opt-in source-bound chain; ordinary plans and their IDs remain unchanged."""
    session, request, policy, approvals = deepcopy((session, request, policy, approvals))
    validate_request(session, request, policy)
    if session.get('package') != package_identity():
        raise InputError('Staged updates require the current source-bound package; explicitly reimport the session')
    check_approvals(session, request, policy, approvals)
    # Authorization diagnostics must not mask malformed, overlapping or protected writes.
    compiled, _ = reset_request(session, request, policy, lower)
    model, writes = edits(session['native']['model'], compiled.get('dataEdits', []),
                          policy['paths'], session['target']['runtime'])
    transitions = bind_transitions(session, compiled, policy)
    draft_resets(model, compiled.get('draftResets', []), transitions['resets'], policy['paths'],
                 session['target']['runtime'], [edit['path'] for edit in compiled.get('dataEdits', [])]
                 + [path for path, _ in writes])
    plans = None
    try:
        ordinary = plan_update(session, request, policy, lower)
    except ObservableOrderError as error:
        intended = error.candidate
    except FormTransitionError as error:
        staging_failure(session, request, 'authorization-required', str(error))
    else:
        if approvals is not None:
            raise InputError('Unused staged approvals; the ordinary plan already has a valid observable order')
        plans, frames, phases = [ordinary], [deepcopy(request)], ['ordinary']
        intended = ordinary['candidate']
    if plans is None:
        if 'transitions' in policy:
            staging_failure(session, request, 'unsupported',
                            'Automatic staging cannot rebind parent host transitions; supply explicit revision-bound stream frames')
        key, insertion = staged_retype(session, request, intended, lower)
        plans, frames, phases = [], [], ['detach', 'write', 'attach']
        current = session
        changes = [{'slotEdits': [{'op': 'detach', 'key': key}]},
                   {'dataEdits': deepcopy(request['dataEdits'])}, {'slotEdits': [insertion]}]
        for index, (phase, change) in enumerate(zip(phases, changes)):
            frame = {'schema': PLAN, 'sessionRef': current['sessionRef'],
                     'baseRevision': current['revision'], 'baseDigest': state_digest(current),
                     'operationId': stage_operation(request, phase), **change}
            granted = policy
            if approvals is not None:
                approval = approvals['frames'][index]
                if (type(approval['baseRevision']) is not int or approval['baseRevision'] != frame['baseRevision']
                        or approval['baseDigest'] != frame['baseDigest'] or approval['requestSha256'] != digest(frame)):
                    raise InputError('Staged approval does not match this frame actual base and request digest')
                granted = approval['policy']
            if (approvals is None and phase == 'detach' and
                    bound_paths(current['native']['nodes']).get(current['keys'][key]['id'], set())
                    & set(granted.get('form', {}).get('fields', {}))):
                staging_failure(session, request, 'authorization-required',
                                'Detaching a registered typed form control requires exact per-frame host form approvals',
                                frame=frame, phase=phase, completed=index)
            try:
                plan = plan_update(current, frame, granted, lower)
            except FormTransitionError as error:
                staging_failure(session, request, 'authorization-required', str(error),
                                frame=frame, phase=phase, completed=index)
            plans.append(plan)
            frames.append(frame)
            current = plan['candidate']
        if (changed(current['native'], intended['native']) or changed(current['keys'], intended['keys'])
                or changed(current.get('retired'), intended.get('retired'))):
            raise InputError('Staged replay differs from the original validated request intent')
    artifact = {'schema': STAGED, 'status': 'planned', **staged_binding(session, request),
                'package': deepcopy(session['package']), 'target': deepcopy(session['target']),
                'policySha256': digest(policy), 'approvalsSha256': digest(approvals),
                'intent': deepcopy(request), 'phases': phases, 'requests': frames, 'plans': plans,
                'frameIds': [plan['operationId'] for plan in plans],
                'candidateSha256': plans[-1]['candidateSha256'], 'clientVerified': False}
    artifact['stagedSha256'] = digest(artifact)
    return artifact


def plan_stream(session, frames, policy, lower=None):
    if not isinstance(frames, list) or not frames or len(frames) > 128:
        raise InputError('Expected between 1 and 128 complete semantic frames')
    plans, seen = [], set()
    for frame in frames:
        plan = plan_update(session, frame, policy, lower)
        if plan['operationId'] in seen:
            raise InputError('Stream operation IDs must be unique')
        seen.add(plan['operationId'])
        plans.append(plan)
        session = plan['candidate']
    return plans
