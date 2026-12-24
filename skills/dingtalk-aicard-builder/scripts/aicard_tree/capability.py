"""Report syntax, host requirements, and runtime qualification separately."""
from . import ROUTE
from .resources import component_slots
from .core import InputError, digest
from .bundle import contract_bundle
from .data_patch import MISSING, pointer, prefix, read
from .guidance import KEYED_INSTRUCTIONS, KEYED_SYNTAX, keyed_example
from .guidance_common import KEYED_COLOR_GUIDANCE, COMPOSITION_GUIDANCE
from .identity import Identity
from .keyed_layout import LAYOUT, layout_codec
from .resources import PROTOCOL
from .update_validation import (HOST_CONTROLS, WRITABLE_CONTROLS, action_grant,
                                protocol, validate_policy, validator)


_codec = layout_codec(ROUTE)
if _codec is not None:
    # Public helper used by standalone markup authoring tools.
    html_fragment = _codec.html_fragment


def discover():
    """Return compact discovery metadata without loading component schemas."""
    from .resources import SKILL
    components = []
    for line in (SKILL / 'references/index/components.md').read_text(encoding='utf-8').splitlines():
        if line.startswith('| `'):
            cells = [cell.strip() for cell in line.strip('|').split('|')]
            components.append({'name': cells[0].strip('`'), 'group': cells[1],
                               'purpose': cells[-1], 'query': 'explain ' + cells[0].strip('`')})
    scenarios = {'content': 'Readable long-form content and media',
                 'detail': 'Structured details and grouped facts',
                 'form': 'Typed inputs, validation and explicit submit actions',
                 'progress': 'Agent/tool execution streams and terminal states; ordinary completion ratios and task lists use detail guidance',
                 'report': 'Reports, comparisons, tables and charts'}
    return {'schema': 'aicard-discovery/v1', 'route': ROUTE, 'components': components,
            'businessBlocks': [{'id': name, 'scenario': description, 'query': 'explain block.' + name}
                               for name, description in scenarios.items()],
            'templates': 'references/templates/README.md',
            'note': 'Business blocks are composition guidance, not executable native components.'}


def explain_block(name):
    from .resources import SKILL
    allowed = {item['id'] for item in discover()['businessBlocks']}
    if name not in allowed:
        raise InputError('Unknown business block: ' + name)
    relative = 'references/patterns/' + name + '.md'
    return {'kind': 'business-block', 'id': name, 'reference': relative,
            'guidance': (SKILL / relative).read_text(encoding='utf-8')}


def inventory(names=None):
    native = protocol()
    available = set(native.components) - {'Surface'}
    names = names or sorted(available)
    unknown = set(names) - set(native.components)
    if unknown:
        raise InputError('Unknown requested component: ' + ', '.join(sorted(unknown)))
    components = []
    for name in names:
        spec = native.component_props(name)
        explained = validator.explain(native, name)
        components.append({'id': 'component.' + name, 'component': name,
                           'syntax': KEYED_SYNTAX,
                           'nativeContract': explained['shard'],
                           'status': 'supported-syntax', 'runtime': 'unqualified',
                           'offline': 'native-schema-and-host-policy-checked',
                           'properties': {prop: {'owner': owner, 'required': prop in spec['required'],
                                                 'forms': sorted(native.slot_kinds(shape, owner))}
                                          for prop, (shape, owner) in sorted(spec['props'].items())},
                           'slots': [{'path': list(path), 'type': mode} for path, mode in component_slots(name)],
                           'eventOnlySlots': explained.get('eventOnlySlots', []),
                           'hostPolicy': ['exact-actions', 'approved-https-resources'] +
                           (['user-owned-bindings'] if name in WRITABLE_CONTROLS else []) +
                           (['explicit-picker-or-upload-grant'] if name in HOST_CONTROLS else [])})
    functions = [{'id': 'function.' + name,
                  'kind': 'effect' if native.is_action_function(name) else 'expression',
                  'nativeContract': native.functions[name][1],
                  'returnType': native.function_spec(name)['returnType'],
                  'status': 'supported-contract', 'runtime': 'unqualified'}
                 for name in sorted(native.functions)] if available <= set(names) else []
    return {'schema': 'aicard-capabilities/v1', 'route': ROUTE, 'sourceProfile': LAYOUT,
            'components': components, 'functions': functions,
            'qualification': {'syntax': f'All {len(available)} native component types have keyed representations; graph and type constraints still apply.',
                              'offline': 'Display creation supports local data without a host. Editable controls, effects and external resources require host grants.',
                              'runtime': 'Unqualified means live-client behavior has not been certified, not that authoring syntax is unavailable.',
                              'migration': 'Existing-key type changes and draft resets require a separately qualified migration.'},
            'lifecycle': {'existingCard': 'local-plan', 'delivery': 'host-adapter',
                          'liveClient': 'unqualified', 'dws': 'unqualified'}}


def choose(requirements, *, fallback, runtime):
    """Select only qualified workflows; a fallback is not a dialect pass."""
    if not isinstance(requirements, list) or not requirements or not all(isinstance(x, str) for x in requirements):
        raise InputError('Provide explicit capability requirements')
    catalog = {item['id'] for item in inventory()['components']}
    supported = set()
    if runtime == 'offline':
        supported = ({'lifecycle.import', 'lifecycle.plan-data', 'lifecycle.plan-layout',
                      'lifecycle.plan-stream'} | {name + '.syntax' for name in catalog})
    gaps = sorted(set(requirements) - supported)
    return {'route': ROUTE if not gaps else 'native' if fallback else None, 'gaps': gaps,
            'dialectQualified': not gaps, 'runtime': runtime}


def typed_field_recipes(host, selected):
    """Build native recipes from trusted types and preserve multiline string values."""
    from copy import deepcopy
    from a2ui_contracts.fields import field_checks
    from .contracts import field_recipe
    from .form_contract import field_definition
    semantics = host.get('policy', {}).get('form', {}).get('fields', host.get('fieldSemantics', {}))
    if not isinstance(semantics, dict):
        raise InputError('fieldSemantics must map binding paths to typed definitions')
    result = []
    for path in selected:
        if path not in semantics:
            continue
        definition = field_definition(semantics[path], host['dataModel'], path)
        value = definition['initial']
        local = {'fields': {'field': definition}, 'fieldRoles': {'field': path}}
        if definition['type'] == 'string' and '\n' in value:
            local['authoringHints'] = {'fields': {'field': {'multiline': True}}}
        result.append({'path': path, 'semantics': deepcopy(definition),
                       'control': field_recipe(local, 'field'),
                       'checks': field_checks(local, ['field'])})
    if _codec is not None:
        for item in result:
            item.update(_codec.field_template(item['control']))
    return result


def model_read_paths(host):
    paths = host.get('modelReadablePaths', [])
    if not isinstance(paths, list) or len(paths) > 512:
        raise InputError('Expected a bounded model read allowlist')
    decoded = {pointer(path) for path in paths}
    if len(decoded) != len(paths):
        raise InputError('Duplicate model read paths')
    return decoded


def authoring_context(host, selection):
    """Expose only explicitly selected, authorized authoring facts from a trusted host."""
    if not isinstance(host, dict) or not isinstance(host.get('dataModel'), dict):
        raise InputError('Authoring context requires a keyed creation host')
    policy = host.get('policy')
    validate_policy(policy)
    readable = model_read_paths(host)
    if not isinstance(selection, dict) or set(selection) - {
            'bindings', 'actions', 'controls', 'rowControls', 'resources', 'attachments', 'httpResources', 'hostResultText'}:
        raise InputError('Expected an explicit authoring context selection')
    if any(not isinstance(value, list) for value in selection.values()):
        raise InputError('Authoring context selections must be lists')
    result = {name: [] for name in ('bindings', 'actions', 'controls', 'rowControls', 'resources', 'attachments', 'httpResources', 'hostResultText')}
    for path in selection.get('bindings', []):
        parts = pointer(path)
        if prefix(parts, ('card', 'flowStatus')) or prefix(('card', 'flowStatus'), parts):
            raise InputError('Transport state is not an authoring binding')
        if parts not in readable:
            raise InputError('Authoring binding lacks model read permission: ' + path)
        enclosing = [(pointer(p, root=True), owner) for p, owner in policy['paths'].items()
                     if prefix(pointer(p, root=True), parts)]
        value = read(host['dataModel'], parts)
        if not enclosing:
            raise InputError('Authoring binding is not granted: ' + path)
        owner = max(enclosing, key=lambda item: len(item[0]))[1]
        if value is MISSING and owner != 'host':
            raise InputError('Authoring binding has no initial value: ' + path)
        if isinstance(value, dict) or isinstance(value, list) and any(isinstance(item, (dict, list)) for item in value):
            raise InputError('Select scalar leaves or a scalar array for authoring: ' + path)
        if isinstance(value, list) and any(prefix(parts, pointer(p, root=True)) and
                                           parts != pointer(p, root=True) for p in policy['paths']):
            raise InputError('Array with separately owned items requires leaf selection: ' + path)
        result['bindings'].append({'path': path, 'owner': owner,
                                  **({'initial': value} if value is not MISSING else {})})
    for name in ('actions', 'controls'):
        for entry in selection.get(name, []):
            required = {'key', 'component', 'propertyPath', 'value'} if name == 'actions' else {'key', 'component'}
            if not isinstance(entry, dict) or set(entry) - {'root'} != required:
                raise InputError('Invalid authoring placement')
            if type(entry.get('root', False)) is not bool:
                raise InputError('Placement root flag must be boolean')
            if (not isinstance(entry['component'], str) or entry['component'] not in protocol().components
                    or entry['component'] == 'Surface'):
                raise InputError('Unknown placement component')
            cid = Identity({}).allocate(entry['key'], entry['component'], root=entry.get('root', False))
            if name == 'actions':
                location = entry['propertyPath']
                if (not isinstance(location, list) or not location
                        or not all(isinstance(p, str) or type(p) is int for p in location)
                        or action_grant(cid, location, entry['value']) not in policy['actions']):
                    raise InputError('Authoring action placement is not granted')
            elif entry['component'] not in HOST_CONTROLS or cid not in policy.get('interactiveControls', []):
                raise InputError('Authoring host control placement is not granted')
            result[name].append(entry)
    for entry in selection.get('rowControls', []):
        if not isinstance(entry, dict) or set(entry) != {
                'key', 'component', 'sourcePath', 'identityPath', 'identities', 'valuePath'}:
            raise InputError('Invalid row authoring placement')
        if not isinstance(entry['component'], str) or entry['component'] not in WRITABLE_CONTROLS:
            raise InputError('Row placement requires an editable component')
        cid = Identity({}).allocate(entry['key'], entry['component'])
        grant = {name: entry[name] for name in ('sourcePath', 'identityPath', 'identities')}
        grant['id'] = cid
        if grant not in policy.get('rowControls', []):
            raise InputError('Row placement is not granted')
        source = pointer(entry['sourcePath'])
        if (not isinstance(entry['valuePath'], str) or entry['valuePath'].startswith('/')
                or not isinstance(entry['identityPath'], str)):
            raise InputError('Row paths must be relative')
        value_path, identity = pointer('/' + entry['valuePath']), pointer('/' + entry['identityPath'])
        rows = read(host['dataModel'], source)
        if not isinstance(rows, list) or [read(row, identity) for row in rows] != entry['identities']:
            raise InputError('Selected row identities differ from the trusted data')
        for i in range(len(entry['identities'])):
            for parts in (source + (str(i),) + value_path, source + (str(i),) + identity):
                if parts not in readable:
                    raise InputError('Row authoring facts lack explicit model read permission')
        result['rowControls'].append(entry)
    for name in ('resources', 'attachments'):
        for entry in selection.get(name, []):
            if entry not in policy.get(name, []):
                raise InputError('Authoring resource is not granted')
            result[name].append(entry)
    for name in ('httpResources', 'hostResultText'):
        for entry in selection.get(name, []):
            required = {'key', 'component', 'propertyPath', 'url'} if name == 'httpResources' else {'key', 'component', 'path', 'action'}
            optional = {'root'} | ({'values'} if name == 'hostResultText' else set())
            if not isinstance(entry, dict) or set(entry) - optional != required or type(entry.get('root', False)) is not bool:
                raise InputError('Invalid authoring display placement')
            if (not isinstance(entry['component'], str) or entry['component'] not in protocol().components
                    or entry['component'] == 'Surface'):
                raise InputError('Unknown display placement component')
            cid = Identity({}).allocate(entry['key'], entry['component'], root=entry.get('root', False))
            exact = {'id': cid, **{key: value for key, value in entry.items() if key not in ('key', 'component', 'root')}}
            if exact not in policy.get(name, []):
                raise InputError('Authoring display placement is not granted')
            if name == 'hostResultText':
                if entry['component'] != 'Text' or not any(item['path'] == entry['path'] and item['owner'] == 'host' for item in result['bindings']):
                    raise InputError('Host-result display requires a selected host-owned binding')
            result[name].append(entry)
    result['runtimeQualification'] = {'status': 'UNQUALIFIED' if any('values' not in entry for entry in result['hostResultText']) else 'qualified',
                                      'clientVerified': False}
    user_paths = [item['path'] for item in result['bindings'] if item['owner'] == 'user']
    result['fieldRecipes'] = typed_field_recipes(host, user_paths)
    result['actionRecipes'] = []
    primary_buttons = {entry['key'] for entry in result['actions']
                       if entry['component'] == 'Button' and entry['propertyPath'] == ['action']}
    for entry in result['actions']:
        if entry['component'] != 'Button':
            continue
        location, value = entry['propertyPath'], entry['value']
        if location == ['action']:
            action = value
        elif location == ['action', 'functionCall'] and entry['key'] not in primary_buttons:
            action = {'functionCall': value}
        else:
            continue
        caption_key = entry['key'] + '-caption'
        if len(caption_key) > 128:
            caption_key = 'caption-' + digest(entry['key'])
        control = {'component':'Button', 'key':entry['key'], 'action':action,
                   'child':{'component':'Text','key':caption_key,'text':'Continue'}}
        form = policy.get('form')
        checks = []
        if form is not None and location == ['action']:
            cid = Identity({}).allocate(entry['key'], 'Button', root=entry.get('root', False))
            submission = form['submissions'].get(cid)
            if submission is not None and action_grant(cid, location, value) == submission['action']:
                paths = set(submission['bindings'].values())
                selected_paths = {recipe['path'] for recipe in result['fieldRecipes']}
                if not paths <= selected_paths:
                    continue
                checks = [c for recipe in result['fieldRecipes'] if recipe['path'] in paths for c in recipe['checks']]
        elif form is None and 'fieldSemantics' in host and location == ['action']:
            from a2ui_contracts.rules import paths
            used = set(paths(value))
            checks = [c for recipe in result['fieldRecipes'] if recipe['path'] in used for c in recipe['checks']]
        if checks:
            control['checks'] = checks
        recipe = {'control': control}
        if _codec is not None:
            recipe.update(_codec.action_template(control))
        result['actionRecipes'].append(recipe)
    return result


def scoped_guide(request, components, functions, context=None):
    """Provide complete executable contracts plus keyed authoring and visual guidance."""
    native = protocol()
    components = components or sorted(set(native.components) - {'Surface'})
    max_components = len(set(native.components) - {'Surface'})
    max_functions = len(native.functions)
    if not request.strip() or len(components) > max_components or len(functions) > max_functions:
        raise InputError(f'Provide a request and at most {max_components} components and {max_functions} functions')
    unknown = set(components) - (set(native.components) - {'Surface'})
    unknown |= set(functions) - set(native.functions)
    if unknown:
        raise InputError('Unknown scoped authoring contracts: ' + ', '.join(sorted(unknown)))
    component_names = list(dict.fromkeys(components))
    function_names = list(dict.fromkeys(functions))
    bundle, bundle_hash = contract_bundle({name: native.components[name][0] for name in component_names}, PROTOCOL, local=True)
    return {'schema': 'aicard-scoped-guide/v1', 'sourceProfile': LAYOUT,
            'request': request, 'route': ROUTE,
            'instructions': ['Preserve requested facts, bindings, actions, and visible steps.',
                             'Use a clear title, concise summary, grouped details and deliberate spacing. Keep required facts visible; collapse optional explanations only. At 360px prefer vertical space for long text and controls.',
                             'Use persistent keys and the selected native child slots. Copy authoringContext.actionRecipes exactly, preserving the authorized key and action; localize only caption text. The guide includes selected schemas and referenced definitions: do not query those schemas again. Compile once sufficient facts are present.',
                             'Return {schema:"aicard-keyed-layout/v1",document:...}. Do not use fields, fieldRef, Field/Action macros, native IDs or message envelopes in this profile.',
                             *KEYED_INSTRUCTIONS,
                             'Use native Table when explicitly requested; otherwise preserve all requested table facts in the chosen supported representation. Use normal text contrast of at least 4.5:1; a matching hue name does not guarantee contrast.',
                             'Bind editable native controls to the user-owned paths in authoringContext. Use native value, bounds, options and checks with exact contract shapes; add visible labels. Place granted actions with the exact key, component, propertyPath and value. No run-local form macros are needed or accepted.',
                             'Text.text accepts strings, finite numeric bindings and numeric-returning expressions; numeric literals remain invalid. Other DynamicString properties require strings, using formatNumber where needed. Numeric controls require numbers, not formatted strings.',
                             'Host-result Text uses only selected hostResultText producer/consumer grants and host-owned result leaves. Arbitrary prompt text is an offline expression with unqualified link effects; real delivery needs an independently trusted result/navigation guard. HTTP requires the exact httpResources placement; never infer it.',
                             'ChoicePicker.value requires an array even for mutuallyExclusive single selection: initialize no selection as [], not an empty string. Template child sources also require arrays. Preserve each binding and correct its initial data type from the selected contract; never remove a binding to silence a type error.',
                             'Host picker/upload controls and external resources require the explicit placements and resources in authoringContext. Do not invent them. The compiler independently verifies the host policy.',
                             'The guide already includes property constraints, enums and all referenced definitions. Resolve local $ref JSON pointers from the contracts object. Use explain only for a missing semantic explanation or example, or a component/function not yet selected; do not repeat schema lookups. Native contracts use IDs for child slots; replace only those slots with nested dialect components.',
                             'Read only relevant design sections or lifecycle details when required by the task. Use discover and explain block.<name> for selected composition guidance. Reference paths below are package-relative.',
                             'Ask for missing host grants; do not invent target identity or permissions.',
                             'Use named explain for additional contracts and route for qualification.'],
            'colorGuidance': KEYED_COLOR_GUIDANCE,
            'compositionGuidance': COMPOSITION_GUIDANCE,
            'example': {'schema': LAYOUT, 'document': keyed_example()},
            'references': ['references/design.md', 'references/lifecycle.md',
                           'references/index/components.md', 'references/index/functions.md',
                           'references/index/tokens.md', 'references/templates/README.md',
                           'references/protocol/examples/README.md'],
            'authoringContext': context or {},
            'contracts': bundle, 'contractsSha256': bundle_hash,
            'functionIndex': sorted(native.functions),
            'components': [{'component': n, 'slots': [{'path':list(p),'type':m} for p,m in component_slots(n)]} for n in component_names],
            'functions': [validator.explain(native, name) for name in function_names]}


def compact_tree_guide(components, functions, context=None, *, request=None):
    """Provide a first-draft guide using public contracts and selected host recipes."""
    native = protocol()
    names = list(dict.fromkeys(components or ('Column', 'Row', 'Text', 'Markdown')))
    function_names = list(dict.fromkeys(functions))
    max_components = len(set(native.components) - {'Surface'})
    max_functions = len(native.functions)
    if len(names) > max_components or len(function_names) > max_functions:
        raise InputError(f'Request at most {max_components} components and {max_functions} functions')
    unknown = (set(names) - (set(native.components) - {'Surface'})) | (set(function_names) - set(native.functions))
    if unknown:
        raise InputError('Unknown scoped authoring contracts: ' + ', '.join(sorted(unknown)))

    def compact_field(field):
        shape = field.get('shape', {})
        constraints = {k: shape[k] for k in ('minimum', 'maximum', 'minLength', 'maxLength', 'minItems', 'maxItems') if k in shape}
        if isinstance(shape.get('enum'), list) and len(shape['enum']) <= 12:
            constraints['enum'] = shape['enum']
        return {'type': field['type'], **({'required': True} if field['required'] else {}),
                **({'accepts': field['accepts']} if field['accepts'] else {}), **constraints}

    selected = []
    for name in names:
        contract = validator.explain(native, name)
        properties = {f['name']: compact_field(f) for f in contract['fields']
                      if f['name'] not in {'id', 'component', 'catalogId'}}
        selected.append({'component': name, 'properties': properties, 'slots': contract['childRefs']})
    selected_functions = []
    for name in function_names:
        contract = validator.explain(native, name)
        selected_functions.append({'name': name, 'returnType': contract['returnType'],
                                   'args': {f['name']: compact_field(f) for f in contract['args']},
                                   **({'hostAction': True} if contract['hostAction'] else {})})

    host_context = {key: value for key, value in (context or {}).items() if value}
    for key in ('fieldRecipes', 'actionRecipes'):
        if key in host_context:
            host_context[key] = [{k: recipe[k] for k in ('path', 'control') if k in recipe}
                                 for recipe in host_context[key]]
    return {'schema': 'aicard-compact-tree-guide/v1', 'sourceProfile': LAYOUT,
            **({'request': request} if request is not None else {}),
            'instructions': [
                'Write one keyed Tree document. Use unique persistent keys and nested objects only in child slots. Wrap it in the example envelope.',
                'Use the request as the source of business facts. For totals, calculate with the individual values before composing the card.',
                'Use bold Text for titles. Keep essential facts visible and use no explicit surface fill unless needed.',
                'Text foreground: common_level1_base_color. Neutral container fill: common_bg_color or common_fg_z1_color. Known light tint: extended_blue0_color. Query ColorToken before using other names.',
                'For forms, submit only declared fields. Copy the action recipe key and action. Localize the caption. When the trusted caller enables --apply-submit-checks, omit the checks property. Otherwise, copy the exact recipe checks as JSON values.',
                'Add a persistent key to the field recipe and keep its binding and bounds. Use a persistent Text label for NumberInput, Switch, ChoicePicker and DateTimeInput.',
                'The selected property summary is for drafting. For nested shapes or additional constraints, look up the specific name with explain or use one full scoped guide.',
                'Use native Table if the user explicitly asks for native Table. A Markdown table can represent an ordinary table. ChoicePicker values and template child sources must be arrays.',
                'Use only selected host grants and bindings. Live behavior and visual contrast require separate verification.',
                'For explicit per-path initialization with offline --data, repeat --initial-path /path in requested order. Otherwise keep root initialization.',
                'Review both themes and widths before finalizing. Resolve contrast at the affected key against its actual background. Preserve data and actions.',
                *(['For authorized navigation use action.functionCall with call openUrl and args.url. An action.event with a URL only reports data. Use event for requested business callbacks, including callbacks carrying URLs. Never infer navigation from payloads.']
                  if any('action' in item['properties'] for item in selected) or 'openUrl' in function_names else []),
            ],
            'example': {'schema': LAYOUT, 'document': {'component': 'Column', 'key': 'body',
                         'children': [{'component': 'Text', 'key': 'title', 'text': 'Service update'}]}},
            'authoringContext': host_context,
            'components': selected, 'functions': selected_functions,
            **({'tableDataExample': {'meta': [{'colKey': 'item', 'colName': 'Item', 'type': 'text'}],
                                     'data': [{'item': 'Example'}]}} if 'Table' in names else {})}


def primary_label_slots(node):
    """Yield static variant owners only. A group owns its inline button labels."""
    if node.get('component') == 'Button' and node.get('variant') == 'primary':
        yield '/variant', node
    elif node.get('component') == 'ButtonGroup' and isinstance(node.get('buttons'), list):
        for index, button in enumerate(node['buttons']):
            if isinstance(button, dict) and button.get('variant') == 'primary':
                yield f'/buttons/{index}/variant', button


def fixed_surface_risks(nodes, mapping, issue):
    """Bound dark contrast only where the painted background is known."""
    import aicard_contrast as contrast
    from .contracts import TEXT_BACKGROUND_ALTERNATIVES

    # Only transparent layout slots inherit paint. A control, overlay, image
    # or unresolved surface stops propagation. Never guess a canvas color.
    parents = {}
    for cid, node in nodes.items():
        kind = node.get('component')
        if kind in ('Row', 'Column'):
            refs = node.get('children')
        elif kind in ('Card', 'Stack'):
            refs = [node.get('child')]
        else:
            continue
        for ref in refs if isinstance(refs, list) else ():
            if isinstance(ref, dict):
                ref = ref.get('componentId')
            if isinstance(ref, str):
                parents[ref] = cid if ref not in parents else None

    def surface(cid):
        layers, seen = [], set()
        while cid in parents and cid not in seen:
            seen.add(cid)
            cid = parents[cid]
            if cid is None:
                break
            node = nodes[cid]
            if node.get('visible') is False or 'backgroundColorToken' in node or 'backgroundImage' in node:
                break
            if 'backgroundColor' not in node:
                if node['component'] == 'Card':
                    break
                continue
            value = node['backgroundColor']
            paint = contrast.rgba(value) if isinstance(value, str) else None
            if paint is None:
                break
            layers.append(paint)
            if paint[3] == 1:
                return cid, layers[::-1]
        return None, []

    for cid, node in nodes.items():
        if node.get('component') != 'Text' or node.get('visible') is False:
            continue
        value = node.get('text')
        if not value or isinstance(value, str) and (not any(map(str.isalnum, value)) or contrast.URL.search(value)):
            continue
        token = node.get('colorToken')
        if 'colorToken' in node:
            if not (isinstance(token, str) and token.startswith('common_level')
                    and token in TEXT_BACKGROUND_ALTERNATIVES):
                continue
            # Web SDK beta.137 uses translucent white for neutral levels on
            # both PC and mobile. Opaque white bounds every such alpha above.
            foreground = (255, 255, 255, 1.0)
            path = '/colorToken'
        else:
            dark = node.get('customDarkColor')
            foreground = contrast.rgba(dark) if isinstance(dark, str) else None
            if not foreground:
                continue
            path = '/customDarkColor'
        background, layers = surface(cid)
        if not layers:
            continue
        size = node.get('sizeToken')
        pixels = contrast.SIZE_PIXELS.get(size, 14) if isinstance(size, str) else 14
        threshold = 3.0 if pixels >= 24 or pixels >= 18.66 and node.get('bold') is True else 4.5
        bound = contrast.ratio(foreground, layers)
        if bound < threshold:
            yield {**issue(cid, path, 'CHECK_FIXED_SURFACE',
                           'Text lacks contrast against the fixed background in dark mode. Prefer background and body text tokens for standard panels. '
                           'If the background must stay fixed, adjust the dark theme text value and recheck all panel content.'),
                   'backgroundId': background, 'backgroundKey': mapping.get(background, {}).get('key'),
                   'backgroundProperty': '/backgroundColor', 'darkContrastUpperBound': bound,
                   'threshold': threshold,
                   'surfaceTokenOptions': list(TEXT_BACKGROUND_ALTERNATIVES['common_level1_base_color'])}


def theme_advice(nodes, mapping, spec):
    """Report preview-dependent paint risks separately from protocol errors."""
    import aicard_contrast as contrast

    def issue(cid, path, code, advice):
        return {'id': cid, 'key': mapping.get(cid, {}).get('key'),
                'property': path, 'code': code, 'advice': advice}

    fallback = {}
    for cid, node in nodes.items():
        for path, _ in primary_label_slots(node):
            yield issue(cid, path, 'CHECK_DARK_BUTTON_LABEL',
                        'Web SDK 3.34.17-beta.81 can override child text colors. Use default for optional '
                        'emphasis, including image references. Keep explicit requirements and actions.')
        if node.get('component') == 'ProgressBar' and contrast.progress_label_visible(node):
            yield issue(cid, '/showLabel', 'CHECK_PROGRESS_LABEL',
                        'The bar label may stay dark on dark surfaces. Set showLabel=false and display '
                        'the same bound value in a theme-aware Text. Preserve its units and precision.')
        if (node.get('component') == 'Card' and isinstance(node.get('backgroundColor'), dict)
                and not node.get('backgroundColorToken')):
            # The pinned Web preview paints a default surface for a custom
            # Card fill. Keep the authored paint intact and test both states.
            fallback[cid] = {**node, 'backgroundColor': '#FFFFFF'}
    yield from fixed_surface_risks(nodes, mapping, issue)
    if fallback:
        existing = {item['id'] for item in contrast.check(nodes, spec)}
        for item in contrast.check({**nodes, **fallback}, spec):
            if item['id'] not in existing:
                yield issue(item['id'], '', 'CHECK_CARD_FILL',
                            'This label loses contrast when Web uses the default Card surface. '
                            'Prefer a neutral foreground on a token surface or place the intended '
                            'solid fill on an inner Row or Column. Check both themes.')


def contrast_report(messages, source_map=None):
    """Use the standalone native measurements and its white default; findings are not protocol errors."""
    from aicard_contrast import measure, MEASURED_ON
    from . import ROUTE
    advice = []
    spec = protocol()

    def inspect_surface(surface_id, nodes):
        for item in theme_advice(nodes, source_map or {}, spec):
            advice.append({**item, 'surfaceId': surface_id})

    findings, unmeasured = measure(messages, spec,
                                   inspect_surface=inspect_surface if ROUTE == 'tree' else None)
    for finding in findings + unmeasured:
        source = (source_map or {}).get(finding['id'])
        if source:
            finding['source'] = {**source, 'pointer': '/document' + source['pointer'].rstrip('/')}
    return {'status': 'FINDINGS' if findings else 'UNMEASURED' if unmeasured or advice else 'NO_KNOWN_FINDINGS',
            **({'themeAdvice': advice} if advice else {}),
            'measuredOn': MEASURED_ON, 'textSurface': '#FFFFFF',
            'findings': findings, 'unmeasured': unmeasured,
            'clientVerified': False, 'darkModeVerified': False,
            'scope': 'Static prediction from pinned light-mode measurements; absence of findings does not prove visual accessibility.'}
