"""Read trusted inputs, compile and publish only complete native artifacts."""
import argparse
from copy import deepcopy
from importlib.metadata import version
import json
import os
from pathlib import Path
import sys
import tempfile

from . import PROFILE, SOURCE_FORMAT, VERSION, ROUTE
from . import compiler
from .contracts import color_role_diagnostics
from .core import InputError, canonical, digest, digest_bytes, loads, write_json
from .envelope import LOCAL_HOST, authoring_host, prepare_authoring, validate_host
from .guidance import guide
from .limits import MAX_SESSION_BYTES, MAX_SOURCE_BYTES, check_document, reusable_json, _check_json_limits
from .partial_compile import CompileError, compile_partial
from .resources import identity, protocol, validate, validator
from .capability import (authoring_context, choose, compact_tree_guide, inventory, scoped_guide, discover,
                         explain_block, contrast_report, model_read_paths)
from .charts import normalize_charts
from .identity import Identity
from .keyed_layout import LAYOUT, at, lower_layout, project
from .data_patch import pointer
from .form_contract import fill_missing_submit_checks
from .state import context, import_session, snapshot, state_digest, validate_target
from .update_plan import StagingRequired, plan_staged_update, plan_stream, plan_update
from .plan_checks import verify_staged
from .update_validation import (message, validate_wire, validate_graph, validate_transport,
                                active_ids, is_writable_control, HOST_CONTROLS, URL_FIELDS, WireBudgetError, wire_budget,
                                author_policy, validate_policy)

REPORT = 'evaluated-' + ROUTE + '-report/v1'


def failure(stage, message, **details):
    return {'schema': REPORT, 'profile': PROFILE, 'status': 'FAIL',
            'error': {'stage': stage, 'message': message}, **details}


def input_json(path, *, source=False, role=None):
    budget = MAX_SESSION_BYTES if role == 'session' else MAX_SOURCE_BYTES
    with path.open('rb') as stream:
        raw = stream.read(budget + 1)
    if len(raw) > budget:
        raise InputError(f'JSON input exceeds {budget // (1024 * 1024)} MiB')
    data = raw.decode('utf-8-sig')
    if source and ROUTE == 'html':
        return compiler.load_envelope(data, role), raw
    value = loads(data)
    check_document(value, role)
    return value, raw


def add_snapshot(output, session):
    # A valid journal can accumulate a model too large or deep for a single
    # snapshot. Preserve the history and never advertise an unreadable file.
    wire = snapshot(session['native'])
    try:
        validate_wire(wire)
        output['snapshot.a2ui.json'] = reusable_json(wire, 'wire')
    except InputError as error:
        return {'snapshotAvailable': False, 'snapshotReason': str(error)}
    return {'snapshotAvailable': True}


def publish(out, artifacts):
    # Stage on the same filesystem. The exclusive mkdir reserves the name
    # without replacing any existing directory, even if another compile won.
    with tempfile.TemporaryDirectory(prefix='.card-compile-', dir=out.parent) as temporary:
        stage = Path(temporary)
        for name, value in artifacts.items():
            if name in {'session.json', 'candidate.json', 'initial.candidate.json', 'pending.create.json'}:
                value = reusable_json(value, 'session')
            if isinstance(value, bytes):
                (stage / name).write_bytes(value)
            else:
                write_json(stage / name, value)
        # Windows rename refuses an existing destination, including an empty directory.
        if os.name == 'nt':
            stage.rename(out)
            return
        out.mkdir()
        try:
            stage.replace(out)
        except OSError:
            out.rmdir()
            raise


def compile_card(args, host, host_raw):
    source, source_raw = input_json(args.input, source=True)
    declared = authoring_host(source, host)
    document = compiler.source_text(source['document'])
    messages, receipt = compile_partial(document, lambda text: compiler.compile_source(text, declared), validate)
    status = receipt['recoveryStatus']
    report = {'schema': REPORT, 'profile': PROFILE, 'sourceFormat': SOURCE_FORMAT,
              'skillVersion': VERSION, 'status': 'PASS', 'sourceSha256': digest_bytes(source_raw),
              'hostSha256': digest_bytes(host_raw),
              'nativeSha256': digest(messages), 'nativeArtifact': 'card.a2ui.json',
              'nativeMessageCount': len(messages), **identity(), 'conversion': {
                  'profile': 'extension-complete-conversion/v2', 'status': status,
                  'complete': status != 'PARTIAL', 'diagnostics': receipt['recoveryDiagnostics']},
              'compiler': receipt}
    diagnostics = color_role_diagnostics(messages, receipt['sourceMap'], receipt['sourceMapSpace'])
    if status == 'PARTIAL':
        return failure('incomplete-conversion', 'Conversion omitted authored content or properties. Repair the source.',
                       conversion=report['conversion'], compiler=receipt,
                       **({'sourceDiagnostics': diagnostics} if diagnostics else {})), 1
    if diagnostics:
        raise CompileError('color-role', 'COLOR_ROLE_MISMATCH: repair text tokens used as container backgrounds.',
                           source_diagnostics=diagnostics,
                           recovery_diagnostics=receipt['recoveryDiagnostics'])
    # Validate the exact bytes that lint will reopen, including expansion caused
    # by lowering, Markdown escaping, native envelopes and JSON serialization.
    card_bytes = (json.dumps(messages, ensure_ascii=False, indent=2, allow_nan=False) + '\n').encode()
    if len(card_bytes) > MAX_SOURCE_BYTES:
        raise CompileError('output-limit', 'Native JSON exceeds the packaged lint limit of 1 MiB')
    try:
        _check_json_limits(messages)
    except InputError as error:
        raise CompileError('output-limit', str(error)) from error
    publish(args.out, {'source.json': source_raw, 'host.json': host_raw, 'declared-host.json': declared,
                       'card.a2ui.json': card_bytes, 'report.json': report})
    return report, 0


class Parser(argparse.ArgumentParser):
    def error(self, message):
        print(json.dumps(failure('arguments', message)))
        raise SystemExit(2)


def arguments(argv):
    parser = Parser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    compile_parser = commands.add_parser('compile')
    compile_parser.add_argument('--input', required=True, type=Path)
    compile_parser.add_argument('--host', type=Path)
    compile_parser.add_argument('--out', required=True, type=Path)
    guide_parser = commands.add_parser('guide')
    guide_parser.add_argument('--host', type=Path)
    guide_parser.add_argument('--request', required=True)
    guide_parser.add_argument('--out', required=True, type=Path)
    lint_parser = commands.add_parser('lint')
    lint_inputs = lint_parser.add_mutually_exclusive_group(required=True)
    lint_inputs.add_argument('--file', type=Path)
    lint_inputs.add_argument('--explain-many', nargs='+', metavar='NAME', help='Query native contracts in one bundle without validating a file')
    lint_parser.add_argument('--preflight', choices=['new-card', 'resources', 'none'], help='Offline preflight; defaults to new-card, or none with --fragment')
    lint_parser.add_argument('--fragment', action='store_true', help='Accept a component or message fragment and perform structural validation only')
    commands.add_parser('explain').add_argument('name')
    commands.add_parser('self-check')
    commands.add_parser('discover')
    commands.add_parser('inventory').add_argument('components', nargs='*')
    scoped = commands.add_parser('guide-keyed')
    scoped.add_argument('--request', required=True)
    scoped.add_argument('--component', action='append', default=[])
    scoped.add_argument('--all-components', action='store_true', help='Explicitly request all component contracts instead of a scoped selection')
    scoped.add_argument('--function', action='append', default=[])
    scoped.add_argument('--host', type=Path, help='Trusted keyed creation descriptor; never copied into the guide')
    scoped.add_argument('--context', type=Path, help='Explicit authoring binding and placement selection; requires --host')
    scoped.add_argument('--out', type=Path, help='Save the guide and return a receipt; omit to return the guide directly')
    scoped.add_argument('--include-guide', action='store_true', help='With --out, also return the complete guide in the receipt')
    if ROUTE == 'tree':
        scoped.add_argument('--format', choices=['full', 'compact'], default='full',
                            help='Compact first-draft property summaries, or complete selected contracts')
        prepare = commands.add_parser('prepare-authoring', help='Convert declared fields and scoped trusted grants into guide-keyed/compile-keyed inputs')
        prepare.add_argument('--declaration', required=True, type=Path, help='Author-declared aicard-authoring-declaration/v1 fields and optional display data')
        prepare.add_argument('--grant', required=True, type=Path, help='Trusted aicard-authoring-grant/v1 identity, submissions, actions, bindings and resources')
        prepare.add_argument('--starter-layout', action='store_true',
                             help='Save a validated editable layout.json from declared fields and one granted submit')
        prepare.add_argument('--presentation', type=Path,
                             help='Author copy JSON: submitLabel plus optional title and description; requires --starter-layout')
        prepare.add_argument('--compact-guide', action='store_true',
                             help='Save guide.json for selected contracts and prepared host recipes')
        prepare.add_argument('--component', action='append', default=[])
        prepare.add_argument('--function', action='append', default=[])
        prepare.add_argument('--out', required=True, type=Path)
    router = commands.add_parser('route')
    router.add_argument('--runtime', required=True)
    router.add_argument('--allow-native', action='store_true')
    router.add_argument('requirements', nargs='+')
    for name in ('compile-keyed', 'import', 'context', 'export', 'plan-update', 'stream'):
        lifecycle = commands.add_parser(name)
        if name in ('compile-keyed', 'import', 'plan-update', 'stream'):
            lifecycle.add_argument('--input', required=True, type=Path)
        if name in ('context', 'export', 'plan-update', 'stream'):
            lifecycle.add_argument('--session', required=True, type=Path)
        if name in ('compile-keyed', 'context', 'export', 'plan-update', 'stream'):
            lifecycle.add_argument('--host', required=name not in ('compile-keyed', 'export'), type=Path)
        if name == 'compile-keyed':
            lifecycle.set_defaults(initial_path=[])
            if ROUTE == 'tree':
                lifecycle.add_argument('--initial-path', action='append', metavar='POINTER',
                                   help='Move an explicit offline data field into a separate initialization message. Repeat in wire order.')
            lifecycle.add_argument('--data', type=Path, help='Initial display data for host-free offline creation; cannot be combined with --host')
            lifecycle.add_argument('--create', type=Path, help='Offline JSON object with surfaceId, native metadata and sendDataModel options; cannot be combined with --host')
            lifecycle.add_argument('--policy', type=Path, help='Trusted policy JSON for explicit whole-model sharing via --create')
            lifecycle.add_argument('--trust', choices=['author'], help='Explicitly infer offline author permissions; cannot be combined with --host and does not authorize delivery')
            lifecycle.add_argument('--strict-quality', action='store_true', help='Reject contrast findings or unmeasured colors before publishing artifacts')
            if ROUTE == 'tree':
                lifecycle.add_argument('--apply-submit-checks', action='store_true',
                                       help='With --host, derive wholly omitted checks for exact registered form buttons')
        if name == 'plan-update':
            lifecycle.add_argument('--staging', choices=['single', 'auto'], default='single',
                                   help='Opt into verified detach/write/attach staging; default keeps one plan')
            lifecycle.add_argument('--stage-approvals', type=Path,
                                   help='Trusted exact per-frame approvals; requires --staging auto')
        if name in ('context', 'export'):
            lifecycle.add_argument('--key', action='append', default=[])
        if name != 'context':
            lifecycle.add_argument('--out', required=True, type=Path)
    coverage = commands.add_parser('capabilities', help='List coverage for the selected authoring profile; defaults to keyed')
    coverage.add_argument('--profile', choices=['keyed', 'evaluated-v1'] if ROUTE == 'tree' else ['keyed'], default='keyed')
    commands.add_parser('contrast', help='Report measured contrast findings separately from native validity').add_argument('--file', type=Path, required=True)
    return parser.parse_args(argv)


def initial_writes(surface, model, paths):
    """Partition offline data before mounting nodes. Never infer writes from keys."""
    base = deepcopy(model) if paths else model
    writes = [message('updateDataModel', surface, path='/', value=base)]
    selected = [(path, pointer(path)) for path in paths]
    ordered = sorted(parts for _, parts in selected)
    for left, right in zip(ordered, ordered[1:]):
        if right[:len(left)] == left:
            raise InputError('Duplicate or overlapping initialization paths')
    for path, parts in selected:
        if not all(parts):
            raise InputError('Empty path segments are unsupported for initialization')
        parent = base
        for part in parts[:-1]:
            if not isinstance(parent, dict):
                raise InputError('Initialization requires object parents')
            parent = parent.get(part)
        if not isinstance(parent, dict) or parts[-1] not in parent:
            raise InputError('Missing, duplicate or overlapping initial path')
        value = parent.pop(parts[-1])
        if value is None:
            raise InputError('Null is a deletion, not a separate initialization value')
        writes.append(message('updateDataModel', surface, path=path, value=value))
    return writes


def lifecycle(args):
    chart_changes = []

    def lower(source, ids, *, root=True):
        nodes, mapping = lower_layout(source, ids, ROUTE, root=root)
        normalized, changes = normalize_charts([{'updateComponents': {'components': nodes}}])
        for change in changes:
            pointer = mapping.get(change['componentId'], {}).get('pointer', '').rstrip('/')
            chart_changes.append({**change, 'pointer': '/document' + pointer + '/data/type'})
        return normalized[0]['updateComponents']['components'], mapping

    lower.route = ROUTE
    package = identity()
    if args.command == 'import':
        request, _ = input_json(args.input)
        session = import_session(request, package)
        try:
            validate_graph(session['native'], request['policy'], empty=True)
            qualification = 'policy-checked'
        except InputError:
            qualification = 'native-only'
        output = {'session.json': session, 'original.json': session['original']}
        snapshot_status = add_snapshot(output, session)
        publish(args.out, output)
        return {'status': 'PASS', 'sessionSha256': state_digest(session), **snapshot_status,
                'history': session['original']['history'], 'qualification': qualification,
                'qualificationScope': 'final-snapshot', 'clientVerified': False}, 0
    if args.command == 'compile-keyed':
        source, _ = input_json(args.input, role='layout')
        apply_submit_checks = getattr(args, 'apply_submit_checks', False)
        if apply_submit_checks and not args.host:
            raise InputError('--apply-submit-checks requires a trusted --host descriptor')
        if args.initial_path and (args.host or not args.data):
            raise InputError('--initial-path requires offline --data and cannot override a host')
        if args.host and args.data:
            raise InputError('--data is only for host-free creation; with --host use its dataModel')
        if args.host and args.trust:
            raise InputError('--trust author is offline only and cannot be combined with --host')
        if args.host and (args.create or args.policy):
            raise InputError('--create and --policy are offline only; with --host use its create and policy')
        local = args.host is None
        author = args.trust == 'author'
        if local:
            data = input_json(args.data)[0] if args.data else {}
            catalog = 'https://dingtalk.com/card/a2ui/catalogs/public/catalog.json'
            create = {'surfaceId': 'local-draft', 'catalogId': catalog}
            if args.create:
                options, _ = input_json(args.create)
                if not isinstance(options, dict) or set(options) - {'surfaceId', 'metadata', 'sendDataModel'}:
                    raise InputError('--create must contain only surfaceId, metadata and sendDataModel')
                if 'surfaceId' in options and (not isinstance(options['surfaceId'], str) or not options['surfaceId'].strip()):
                    raise InputError('Expected a nonempty native surfaceId')
                create.update(options)
            share_model = create.get('sendDataModel') is True
            if args.policy and not share_model:
                raise InputError('--policy requires --create with sendDataModel true')
            if share_model:
                if not args.policy:
                    raise InputError('Whole-model sharing requires an explicit --policy grant')
                policy, _ = input_json(args.policy)
                validate_policy(policy)
                if not policy['allowWholeModel'] or catalog not in policy['catalogs']:
                    raise InputError('Whole-model sharing for the draft catalog is not granted by the supplied policy')
            host = {'create': create,
                    'dataModel': data, 'sessionRef': None, 'target': None,
                    'policy': {'schema': 'aicard-update-policy/v1', 'paths': {'/': 'server'},
                               'actions': [], 'resources': [], 'allowWholeModel': share_model,
                               'catalogs': [catalog]}}
        else:
            host, _ = input_json(args.host)
        if not isinstance(host, dict) or set(host) - {'fieldSemantics', 'modelReadablePaths'} != {
                'sessionRef', 'target', 'policy', 'create', 'dataModel'}:
            raise InputError('Expected a trusted keyed-creation host descriptor')
        if not isinstance(host['create'], dict) or set(host['create']) - {
                'surfaceId', 'catalogId', 'metadata', 'sendDataModel'} or not isinstance(host['dataModel'], dict):
            raise InputError('Expected surface metadata and an initial object data model')
        if not isinstance(host['create'].get('surfaceId'), str):
            raise InputError('Expected host-owned surface identity')
        model_read_paths(host)
        pending = False
        if not local:
            validate_target(host['target'], allow_pending=True)
            pending = 'bizId' not in host['target']
            form = host['policy'].get('form') if isinstance(host['policy'], dict) else None
            if 'fieldSemantics' in host and (
                    not isinstance(form, dict) or host['fieldSemantics'] != form.get('fields')):
                raise InputError('Typed host fields require a matching policy.form; regenerate the creation descriptor')
        ids = Identity({}, allow_generated=local)
        nodes, mapping = lower(source, ids)
        effective_source = source
        added_checks = {}
        if apply_submit_checks:
            validate_policy(host['policy'])
            added_checks = fill_missing_submit_checks(nodes, host['dataModel'], host['policy'])
            if added_checks:
                effective_source = deepcopy(source)
                for component_id, checks in added_checks.items():
                    location = pointer(mapping[component_id]['pointer'], root=True)
                    at(effective_source['document'], location)['checks'] = checks
        if local and not author and any(is_writable_control(node) or node['component'] in HOST_CONTROLS for node in nodes):
            raise InputError('Editable or host controls require --host with explicit ownership and grants, or --trust author for an offline draft')
        if local and not author:
            media = {'Image', 'ImageList', 'ImageCarousel', 'Avatar', 'AvatarGroup', 'AudioPlayer', 'Video', 'File'}
            def has_resource_field(value):
                if isinstance(value, list):
                    return any(has_resource_field(item) for item in value)
                if isinstance(value, dict):
                    return any((key in URL_FIELDS and child not in (None, '')) or has_resource_field(child)
                               for key, child in value.items())
                return False
            if has_resource_field(nodes):
                raise InputError('Resource fields require --host with explicit grants or --trust author for an offline draft')
            if any(node['component'] in media for node in nodes):
                raise InputError('Media components require --host with explicit resource grants or --trust author for an offline draft')
            for node in nodes:
                rich_text = [node.get('fallbackMarkdown')]
                if node['component'] == 'Markdown':
                    rich_text.append(node.get('content'))
                if any(isinstance(value, dict) for value in rich_text):
                    raise InputError('Computed Markdown requires --host or explicit --trust author for an offline draft')
        surface = host['create']['surfaceId']
        wire = [{'version': 'v1.0', 'createSurface': host['create']},
                *initial_writes(surface, host['dataModel'], args.initial_path),
                message('updateComponents', surface, components=nodes)]
        diagnostics = color_role_diagnostics(wire, {
            cid: '/document' + info['pointer'].rstrip('/') for cid, info in mapping.items()
        }, 'keyed-layout')
        if diagnostics:
            raise CompileError('color-role', diagnostics[0]['code'] + ': use a supported container background token.',
                               source_diagnostics=diagnostics)
        validate_wire(wire, outbound=True)
        if author:
            host['policy'] = author_policy(nodes, host['dataModel'], host['create'],
                                           allow_whole_model=host['policy']['allowWholeModel'])
        if local:
            validate_graph({'nodes': {node['id']: node for node in nodes}, 'model': host['dataModel'],
                            'create': host['create'], 'deleted': False}, host['policy'])
        else:
            validate_transport(wire, host['target'])
            session = import_session({'schema': 'aicard-session-import/v1', 'sessionRef': host['sessionRef'],
                                      'target': host['target'], 'policy': host['policy'], 'messages': wire,
                                      'keys': {key: item['id'] for key, item in ids.keys.items()}}, package,
                                     pending=pending, strict_effects=True)
            session['sourceMap'] = mapping
            session['layoutSource'] = effective_source
        # Static checks need the complete model, including explicitly split fields.
        check_wire = wire
        if args.initial_path:
            check_wire = [wire[0], *initial_writes(surface, host['dataModel'], []), wire[-1]]
        quality = contrast_report(check_wire, mapping)
        if local and args.strict_quality and quality.get('themeAdvice'):
            return failure('visual-quality',
                           'THEME_CONTRAST: follow quality.themeAdvice and recompile. Keep facts, bindings '
                           'and actions intact. If an explicit requirement conflicts, retain it in an '
                           'advisory draft without --strict-quality and report the unresolved risk.',
                           quality=quality), 1
        if args.strict_quality and (quality['findings'] or quality['unmeasured']):
            return failure('visual-quality', 'TEXT_CONTRAST: repair measured findings and unresolved colors, or omit --strict-quality for an advisory draft.',
                           quality=quality), 1
        report = {'status': 'PASS', 'mode': 'offline-draft' if local else 'host-managed',
                  'sourceFormat': LAYOUT, 'skillVersion': VERSION,
                  'acknowledged': False, 'clientVerified': False, 'nativeSha256': digest(wire),
                  'quality': quality, 'wireBudget': wire_budget(wire), **package}
        from .display_policy import result_text_qualification
        if ROUTE == 'tree':
            report['componentIds'] = {key: item['id'] for key, item in ids.keys.items()}
        if args.initial_path:
            report['initialPaths'] = args.initial_path
        report['runtimeQualification'] = result_text_qualification(
            {'nodes': {node['id']: node for node in nodes}, 'model': host['dataModel'],
             'create': host['create'], 'deleted': False}, host['policy'])
        report['runtimeQualification'].update(scope='host-result-resource-effects', clientVerified=False)
        if chart_changes:
            report['changes'] = chart_changes
        if added_checks:
            report['appliedSubmitChecks'] = [{'key': mapping[cid]['key'], 'checkCount': len(checks)}
                                             for cid, checks in added_checks.items()]
        if local:
            artifacts = {'card.a2ui.json': wire, 'source.json': source, 'report.json': report}
            if author:
                report['trust'] = 'author'
                artifacts['author-policy.json'] = host['policy']
            publish(args.out, artifacts)
            return report, 0
        report['candidateSha256'] = state_digest(session)
        report['deliveryState'] = 'pending-identity' if pending else 'unacknowledged'
        candidate_file = 'pending.create.json' if pending else 'initial.candidate.json'
        publish(args.out, {candidate_file: session, 'card.a2ui.json': wire, 'source.json': source,
                          'report.json': report})
        return report, 0
    session, _ = input_json(args.session, role='session')
    if not isinstance(session, dict) or session.get('schema') != 'aicard-session/v1' or session.get('package') != package:
        raise InputError('Session profile/package changed; explicitly reimport and reconcile keys')
    if args.command == 'export':
        if len(args.key) > 1:
            raise InputError('Export takes at most one subtree key')
        output = {'original.json': session['original']}
        snapshot_status = add_snapshot(output, session)
        qualification = 'native-only'
        if args.host:
            policy, _ = input_json(args.host)
            validate_policy(policy)
            validate_graph(session['native'], policy, empty=True)
        if args.key or 'root' in session['native']['nodes'] and not session['native']['deleted']:
            try:
                key = args.key[0] if args.key else None
                layout = project(session, ROUTE, key)
                raw = reusable_json(layout, 'layout')
                root_id = session['keys'][key]['id'] if key else 'root'
                ids = Identity(deepcopy(session['keys']))
                rebuilt, _ = lower(loads(raw.decode()), ids, root=root_id == 'root')
                if any(node != session['native']['nodes'].get(node['id']) for node in rebuilt):
                    raise InputError('The projected layout would change native properties')
                output['layout.json'] = raw
                if root_id not in active_ids(session['native']['nodes']):
                    qualification = 'detached-projection'
                else:
                    qualification = 'editable-projection' if args.host else 'unchecked-projection'
            except InputError:
                if args.key:
                    raise
                qualification = 'opaque'
        publish(args.out, output)
        return {'status': 'PASS', 'sessionSha256': state_digest(session), **snapshot_status, 'qualification': qualification}, 0
    policy, _ = input_json(args.host)
    if args.command == 'context':
        info = context(session, policy, args.key)
        info['contracts'] = inventory([entry['component'] for entry in info['selected']]) if args.key else {}
        return {'status': 'PASS', **info}, 0
    request, _ = input_json(args.input, role='update')
    if args.command == 'plan-update':
        if args.stage_approvals and args.staging != 'auto':
            raise InputError('--stage-approvals requires --staging auto')
        if args.staging == 'auto':
            approvals = input_json(args.stage_approvals)[0] if args.stage_approvals else None
            staged = plan_staged_update(session, request, policy, lower, approvals=approvals)
            verify_staged(session, staged, request, policy, lower, approvals=approvals)
            publish(args.out, {'staged.json': staged, 'plans.json': staged['plans'],
                              'candidate.json': staged['plans'][-1]['candidate']})
            return {'status': 'PASS', 'staging': 'auto', 'frames': len(staged['plans']),
                    'operationId': staged['operationId'], 'frameIds': staged['frameIds'],
                    'stagedSha256': staged['stagedSha256'], 'baseSha256': staged['baseDigest'],
                    'candidateSha256': staged['candidateSha256'], 'clientVerified': False}, 0
        plan = plan_update(session, request, policy, lower)
        publish(args.out, {'plan.json': plan, 'delta.a2ui.json': plan['delta'],
                           'candidate.json': plan['candidate']})
        return {'status': 'PASS', 'operationId': plan['operationId'], 'messageCount': len(plan['delta']),
                'planSha256': plan['planSha256'], 'baseSha256': plan['baseDigest'],
                'candidateSha256': plan['candidateSha256'], 'deltaSha256': plan['deltaSha256'],
                'quality': plan['quality'], 'wireBudget': wire_budget(plan['delta'])}, 0
    plans = plan_stream(session, request, policy, lower)
    publish(args.out, {'plans.json': plans})
    return {'status': 'PASS', 'frames': len(plans), 'plansSha256': digest(plans)}, 0


def run(args):
    if args.command in {'compile-keyed', 'import', 'export', 'context', 'plan-update', 'stream'}:
        return lifecycle(args)
    if args.command == 'discover':
        return discover(), 0
    if args.command == 'inventory':
        return inventory(args.components), 0
    if args.command == 'guide-keyed':
        if args.all_components and args.component:
            raise InputError('Choose --component selections or --all-components, not both')
        if args.include_guide and not args.out:
            raise InputError('--include-guide requires --out; omit both to return the guide directly')
        if len(args.request.encode()) > MAX_SOURCE_BYTES:
            raise InputError('Request exceeds the 1 MiB input limit')
        if bool(args.host) != bool(args.context):
            raise InputError('Provide --host and --context together for trusted authoring facts')
        context = authoring_context(input_json(args.host)[0], input_json(args.context)[0]) if args.host else None
        compact = getattr(args, 'format', 'full') == 'compact'
        if compact and (args.all_components or not args.request.strip()):
            raise InputError('The compact Tree guide requires a nonempty request and selected components or defaults')
        prompt = (compact_tree_guide(args.component, args.function, context, request=args.request) if compact else
                  scoped_guide(args.request, args.component, args.function, context))
        if not args.out:
            return prompt, 0
        with args.out.open('x', encoding='utf-8') as stream:
            stream.write(canonical(prompt) + '\n')
        receipt = {'status': 'PASS', 'guideSha256': digest(prompt),
                   'componentScope': 'selected' if args.component else 'default' if compact else 'all',
                   'componentCount': len(prompt['components'])}
        if args.include_guide:
            receipt['guide'] = prompt
        return receipt, 0
    if args.command == 'prepare-authoring':
        if args.starter_layout != bool(args.presentation):
            raise InputError('--starter-layout and --presentation must be supplied together')
        if not args.compact_guide and (args.component or args.function):
            raise InputError('Component and function selections require --compact-guide')
        declaration, declaration_raw = input_json(args.declaration)
        grant, grant_raw = input_json(args.grant)
        descriptor, selection = prepare_authoring(declaration, grant)
        if args.starter_layout and len(grant.get('submissions', [])) > 1:
            raise InputError('Starter layout supports one submission; use a custom keyed layout for multiple submissions')
        context = authoring_context(descriptor, selection)
        validate_wire([{'version': 'v1.0', 'createSurface': descriptor['create']},
                       message('updateDataModel', descriptor['create']['surfaceId'],
                               path='/', value=descriptor['dataModel'])], outbound=True)
        artifacts = {'creation.json': descriptor, 'selection.json': selection}
        if args.starter_layout:
            from .starter import starter_layout
            presentation, presentation_raw = input_json(args.presentation)
            layout = starter_layout(context, descriptor, presentation)
            nodes, _ = lower_layout(layout, Identity({}), ROUTE)
            wire = [{'version': 'v1.0', 'createSurface': descriptor['create']},
                    message('updateDataModel', descriptor['create']['surfaceId'], path='/', value=descriptor['dataModel']),
                    message('updateComponents', descriptor['create']['surfaceId'], components=nodes)]
            validate_wire(wire, outbound=True)
            validate_transport(wire, descriptor['target'])
            validate_graph({'nodes': {node['id']: node for node in nodes}, 'model': descriptor['dataModel'],
                            'create': descriptor['create'], 'deleted': False}, descriptor['policy'])
            artifacts['layout.json'] = layout
        if args.compact_guide:
            components = dict.fromkeys([
                *(args.component or ('Column', 'Text')),
                *(recipe['control']['component'] for group in ('fieldRecipes', 'actionRecipes') for recipe in context[group]),
            ])
            artifacts['guide.json'] = compact_tree_guide(list(components), args.function, context)
        publish(args.out, artifacts)
        return {'status': 'PASS', 'schema': 'aicard-authoring-preparation/v1',
                'provenance': 'author-declared-deterministic-transform',
                'fieldContractSource': 'trusted-grant' if 'fieldContracts' in grant else 'author-declaration',
                'declarationSha256': digest_bytes(declaration_raw), 'grantSha256': digest_bytes(grant_raw),
                'creationSha256': digest(descriptor), 'selectionSha256': digest(selection),
                **({'guideSha256': digest(artifacts['guide.json'])} if args.compact_guide else {}),
                **({'layoutSha256': digest(artifacts['layout.json']),
                    'presentationSha256': digest_bytes(presentation_raw),
                    'layoutProfile': 'typed-form-starter/v1'} if args.starter_layout else {}),
                'bindings': selection['bindings'],
                'actions': [{'key': item['key'], **({'event': item['value']['event']['name']}
                             if 'event' in item['value'] else {'function': item['value']['call']})}
                            for item in selection['actions']],
                'next': (['compile-keyed --input layout.json --host creation.json'] if args.starter_layout else
                         ['guide-keyed --request <task> --host creation.json --context selection.json',
                          'compile-keyed --input <source> --host creation.json'])}, 0
    if args.command == 'route':
        result = choose(args.requirements, fallback=args.allow_native, runtime=args.runtime)
        return result, 0 if result['route'] else 1
    if args.command == 'capabilities':
        if args.profile == 'evaluated-v1':
            from .guidance import capabilities
            return capabilities(), 0
        return inventory(), 0
    if args.command in {'compile', 'guide'}:
        host, host_raw = input_json(args.host) if args.host else (LOCAL_HOST, canonical(LOCAL_HOST).encode())
        validate_host(host)
        if args.command == 'compile':
            return compile_card(args, host, host_raw)
        if not args.request.strip() or len(args.request.encode()) > MAX_SOURCE_BYTES:
            raise InputError('Request must be nonempty and within 1 MiB')
        prompt = guide(host, args.request)
        with args.out.open('x', encoding='utf-8') as stream:
            stream.write(prompt)
        return {'status': 'PASS', 'promptSha256': digest_bytes(prompt.encode()), 'profile': PROFILE}, 0
    if args.command == 'lint':
        if args.explain_many:
            if args.preflight or args.fragment:
                raise InputError('--explain-many cannot be combined with file validation options')
            result = validator.explain_many(protocol(), args.explain_many)
            return result, 1 if any(item['kind'] == 'unknown' for item in result['contracts']) else 0
        if args.fragment and args.preflight not in (None, 'none'):
            raise InputError('--fragment is structural only; do not combine it with preflight')
        card, _ = input_json(args.file)
        validation = validate(card, preflight_mode=args.preflight or ('none' if args.fragment else 'new-card'),
                              fragment=args.fragment)
        if ROUTE == 'tree' and validation['valid'] and not args.fragment:
            quality = contrast_report(card)
            validation['quality'] = quality
            validation['qualityStatus'] = ('FAIL' if quality['findings'] else
                                           'UNMEASURED' if quality['status'] == 'UNMEASURED' else 'PASS')
        return validation, 0 if validation['valid'] else 1
    if args.command == 'contrast':
        card, _ = input_json(args.file)
        validate_wire(card)
        report = contrast_report(card)
        return report, 1 if report['status'] != 'NO_KNOWN_FINDINGS' else 0
    if args.command == 'explain':
        if args.name.startswith('block.'):
            return explain_block(args.name[6:]), 0
        result = validator.explain(protocol(), args.name)
        if result['kind'] == 'unknown':
            raise InputError('Unknown native contract: ' + args.name)
        return result, 0
    protocol()
    return {'status': 'PASS', 'profile': PROFILE, 'sourceFormat': SOURCE_FORMAT,
            'defaultSourceFormat': LAYOUT, 'skillVersion': VERSION,
            'dependencies': {name: version(name) for name in ('jsonschema', 'referencing')}, **identity()}, 0


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    try:
        if ROUTE == 'html':
            compiler.check_arguments(argv)
        result, code = run(arguments(argv))
    except CompileError as error:
        result = failure(error.stage, str(error), sourceDiagnostics=error.source_diagnostics,
                         recoveryDiagnostics=error.recovery_diagnostics, nativeValidation=error.validation)
        code = 1
    except StagingRequired as error:
        result, code = failure('staging', str(error), staging=error.report), 1
    except WireBudgetError as error:
        result, code = failure('wire-budget', str(error), wireBudget=error.budget), 1
    except (ValueError, RecursionError, FileNotFoundError, FileExistsError) as error:
        result, code = failure('input', str(error)), 1
    except (validator.DependencyError, validator.PythonEnvironmentError) as error:
        result, code = failure('infrastructure', 'Use Python 3.10+ with the bundled validator requirements.',
                               detail=str(error), requirements='scripts/requirements.txt'), 2
    except (OSError, RuntimeError, ImportError) as error:
        result, code = failure('infrastructure', str(error)), 2
    print(json.dumps(result, ensure_ascii=True, allow_nan=False))
    return code
