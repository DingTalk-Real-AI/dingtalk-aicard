"""Validate explicit update plans without reading or writing host state."""
from copy import deepcopy
from .capability import contrast_report
from .core import InputError, digest
from .data_patch import edits
from .display_policy import require_result_text_delivery, update_result_text_qualification
from .state import fold, state_digest
from .transitions import bind_transitions, draft_resets, prepare_migrations, verify_migrations
from .update_plan import (STAGED, active_snapshot, changed, draft_impact,
    frame_quality, protect_controls, plan_staged_update, revoked_candidate,
    validate_color_transition, verify_form_transition)
from .update_validation import (WRITABLE_CONTROLS, active_ids, validate_graph, validate_policy,
    validate_transport, validate_wire)


def verify_staged(session, staged, request, policy, lower=None, *, approvals=None):
    """Verify against external source intent and package, then independently replay each plan.

    Re-sealing hashes cannot authorize different candidates, impacts, identities,
    source maps or frame requests: reproduce exact compiler output from trusted inputs.
    """
    if not isinstance(staged, dict) or staged.get('schema') != STAGED:
        raise InputError('Expected a source-bound staged update artifact')
    expected = plan_staged_update(session, request, policy, lower, approvals=approvals)
    if changed(staged, expected):
        raise InputError('Staged artifact differs from the original source-bound request and verified frames')
    current = deepcopy(session)
    for index, plan in enumerate(staged['plans']):
        granted = approvals['frames'][index]['policy'] if approvals is not None else policy
        verify_plan(current, plan, granted)
        current = plan['candidate']
    return current


def verify_plan(session, plan, policy, *, delivery=False, adapter=None):
    validate_policy(policy)
    target, delta, candidate = session['target'], plan['delta'], plan['candidate']
    operation = plan.get('operationId')
    if (plan.get('baseDigest') != state_digest(session) or plan.get('baseRevision') != session['revision']
            or type(plan.get('baseRevision')) is not int or plan.get('sessionRef') != session['sessionRef']
            or not isinstance(operation, str) or not operation.strip() or len(operation) > 128
            or plan.get('target') != target
            or plan.get('policySha256') != digest(policy)
            or plan.get('deltaSha256') != digest(delta)
            or plan.get('candidateSha256') != state_digest(candidate)
            or plan.get('planSha256') != digest({k: v for k, v in plan.items() if k != 'planSha256'})
            or candidate.get('revision') != session['revision'] + bool(delta)
            or delta and candidate.get('policySha256') != digest(policy)
            or any(candidate.get(k) != session[k] for k in ('target', 'sessionRef', 'package', 'original'))):
        raise InputError('Plan was changed or does not match the acknowledged base and policy')
    if not isinstance(delta, list):
        raise InputError('Expected a native delta message array')
    if delta:
        validate_wire(delta, outbound=True)
        validate_transport(delta, target)
    definitions = [node for wire in delta
                   for node in wire.get('updateComponents', {}).get('components', [])]
    data = [wire['updateDataModel'] for wire in delta if 'updateDataModel' in wire]
    transitions = {'resets': [], 'migrations': []}
    if 'transitions' in policy:
        if 'transitions' not in plan or changed(plan['transitions'], policy['transitions']):
            raise InputError('Plan transitions differ from the trusted host policy')
        if any('deleteSurface' in wire for wire in delta):
            raise InputError('Host transitions cannot be combined with deletion')
        # Delivery artifacts contain native definitions, not the request layout.
        # Supply the actual emitted layout to the shared request binder; exact
        # migration definitions and their identity mappings are checked below.
        binding = {**plan, 'layout': definitions} if definitions else plan
        transitions = bind_transitions(session, binding, policy)
    elif 'transitions' in plan or 'transitionRuntime' in plan:
        raise InputError('Transition metadata requires a trusted host policy')
    reset_paths = {grant['path'] for grant in transitions['resets']}
    reset_operations = [{'path': payload['path'], 'value': payload['value']}
                        for payload in data if payload['path'] in reset_paths]
    draft_resets(session['native']['model'], reset_operations, transitions['resets'],
                 policy['paths'], target['runtime'],
                 [payload['path'] for payload in data if payload['path'] not in reset_paths])
    identities = deepcopy(session)
    migrations = prepare_migrations(session, identities, transitions['migrations'])
    mappings = {entry['id']: {'key': key} for key, entry in candidate['keys'].items()}
    migrated = verify_migrations(definitions, mappings, migrations)
    for cid, definition in migrated.items():
        if (sum(node['id'] == cid for node in definitions) != 1
                or cid not in active_ids(candidate['native']['nodes'])
                or changed(candidate['native']['nodes'].get(cid), definition)):
            raise InputError('Migration must consume one exact definition and remain attached')
    for node in definitions:
        acknowledged = session['native']['nodes'].get(node['id'])
        if (acknowledged is not None and node['id'] not in migrated
                and node['component'] != acknowledged['component']
                and {node['component'], acknowledged['component']} & WRITABLE_CONTROLS):
            raise InputError('A same-ID input control type change requires an exact host migration or a remount')
    impact = {'changedDefinitions': [node['id'] for node in definitions],
              'writtenPaths': [payload['path'] for payload in data],
              'detachedIds': sorted(active_ids(session['native']['nodes'])
                                    - active_ids(candidate['native']['nodes'])),
              'deletedSurface': candidate['native']['deleted']}
    if not candidate['native']['deleted']:
        impact.update(draft_impact(session['native'], candidate['native'], impact['writtenPaths']))
    if 'transitions' in policy:
        impact['intentionalResetPaths'] = [grant['path'] for grant in transitions['resets']]
        impact['migratedKeys'] = [grant['key'] for grant in transitions['migrations']]
    if changed(plan.get('impact'), impact):
        raise InputError('Plan impact declarations do not match the authorized wire operations')
    if not delta:
        if 'form' in transitions:
            raise InputError('Unused host form transition; a no-op cannot adopt a changed live contract')
        validate_graph(session['native'], policy, empty=True)
        verify_form_transition(session, session['native'], policy, transitions=transitions)
        if changed(session, candidate):
            raise InputError('A no-op cannot change session state')
        qualification = update_result_text_qualification(session['native'], delta, target, policy)
        if changed(plan.get('runtimeQualification'), qualification):
            raise InputError('Runtime qualification does not match independently replayed host-result effects')
        if delivery:
            require_result_text_delivery(session['native'], policy, target, adapter)
        return
    deleting = len(delta) == 1 and 'deleteSurface' in delta[0]
    revocation = 'revokeKeys' in plan
    if revocation:
        revoked = revoked_candidate(session, plan['revokeKeys'], policy)
        if (len(delta) != 1 or 'updateComponents' not in delta[0]
                or changed(candidate['native'], revoked['native'])):
            raise InputError('Revocation can only detach the requested active subtrees')
        old = session['native']['nodes']
        expected = {cid: node for cid, node in revoked['native']['nodes'].items() if changed(old.get(cid), node)}
        if {node['id']: node for node in delta[0]['updateComponents']['components']} != expected:
            raise InputError('Revocation contains unrelated component changes')
    elif not deleting:
        verify_form_transition(session, session['native'], policy, transitions=transitions)
        base_policy = policy
        if 'form' in transitions:
            # Only the old form is retained; revoked effects remain revoked.
            base_policy = {name: value for name, value in policy.items() if name != 'form'}
            if session.get('formContract') is not None:
                base_policy['form'] = session['formContract']
        validate_graph(session['native'], base_policy, empty=True)
    if candidate.get('formContract') != policy.get('form'):
        raise InputError('Candidate does not retain the current host form contract')
    verify_form_transition(session, candidate['native'], policy, revocation=revocation, transitions=transitions)
    replay = deepcopy(session['native'])
    observed = []
    quality = []
    initial_quality = contrast_report(active_snapshot(replay)) if 'quality' in plan else None
    for wire in delta:
        if 'createSurface' in wire or ('deleteSurface' in wire and (len(delta) != 1 or not policy.get('allowDelete'))):
            raise InputError('Invalid lifecycle operation in an existing-card plan')
        if 'updateDataModel' in wire:
            payload = wire['updateDataModel']
            path = payload.get('path')
            if path not in reset_paths:
                edit = ({'op': 'remove', 'path': path} if payload['value'] is None else
                        {'op': 'set', 'path': path, 'value': payload['value']})
                edits(replay['model'], [edit], policy['paths'], target['runtime'])
        previous = deepcopy(replay)
        fold(replay, wire, target)
        validate_graph(replay, policy, empty=True)
        validate_color_transition(previous, replay)
        if not replay['deleted']:
            protect_controls(previous['nodes'], replay['nodes'], migrated=migrated)
            # A migration to a read-only type must not erase the old control's
            # placement protection for subsequent observable frames.
            if migrated:
                protect_controls(session['native']['nodes'], replay['nodes'], migrated=migrated)
        observed.append(digest(replay))
        if initial_quality is not None:
            quality.append(frame_quality(replay, initial_quality))
    if initial_quality is not None and quality != plan['quality']:
        raise InputError('Plan quality receipt does not match wire replay')
    if changed(replay, candidate['native']) or observed != plan.get('observableNativeSha256'):
        raise InputError('Acknowledgement candidate does not match wire replay')
    retired, previous_retired = candidate.get('retired', {}), session.get('retired', {})
    if not isinstance(retired, dict) or any(retired.get(cid) != kind for cid, kind in previous_retired.items()):
        raise InputError('Candidate forgets a retired native ID')
    remounted = set()
    for key, identity in identities['keys'].items():
        current = candidate['keys'].get(key)
        if current == identity:
            continue
        kinds = {identity['component'], (current or {}).get('component')}
        if (isinstance(current, dict) and set(current) == {'id', 'component'}
                and current['id'] == identity['id'] and not kinds & WRITABLE_CONTROLS):
            continue
        if (isinstance(current, dict) and set(current) == {'id', 'component'}
                and identity['id'] != 'root' and kinds & WRITABLE_CONTROLS
                and current['component'] != identity['component']
                and current['id'] == 'k-' + digest(identity['id'] + '>' + current['component'])[:24]
                and retired.get(identity['id']) == identity['component']
                and identity['id'] not in previous_retired):
            remounted.add(identity['id'])
            continue
        raise InputError('Candidate remaps an acknowledged component key')
    if set(retired) - set(previous_retired) != remounted or set(retired) & active_ids(replay['nodes']):
        raise InputError('Retired native IDs must be exactly the detached remounted controls')
    indexed = {entry['id']: entry['component'] for entry in candidate['keys'].values()}
    if (len(indexed) != len(candidate['keys']) or set(indexed) & set(retired)
            or {**indexed, **retired} != {cid: node['component'] for cid, node in replay['nodes'].items()}):
        raise InputError('Candidate identity index does not match retained definitions')
    qualification = update_result_text_qualification(session['native'], delta, target, policy)
    if changed(plan.get('runtimeQualification'), qualification):
        raise InputError('Runtime qualification does not match independently replayed host-result effects')
    if delivery:
        update_result_text_qualification(session['native'], delta, target, policy, delivery=True, adapter=adapter)
