"""Preserve explicit layout and reject known silent translator losses."""
import copy
import math
import re

from .core import InputError

SHARED_PROFILE = 'layout-fidelity/v2'
# Local qualification registry from Node v24.19.0 Intl.supportedValuesOf('currency').
# This is an explicit engineering profile, not a complete/current ISO registry.
QUALIFIED_CURRENCIES = frozenset('''AED AFN ALL AMD ANG AOA ARS AUD AWG AZN BAM BBD BDT BGN BHD BIF BMD BND BOB BRL BSD BTN BWP BYN BZD CAD CDF CHF CLP CNY COP CRC CUC CUP CVE CZK DJF DKK DOP DZD EGP ERN ETB EUR FJD FKP GBP GEL GHS GIP GMD GNF GTQ GYD HKD HNL HRK HTG HUF IDR ILS INR IQD IRR ISK JMD JOD JPY KES KGS KHR KMF KPW KRW KWD KYD KZT LAK LBP LKR LRD LSL LYD MAD MDL MGA MKD MMK MNT MOP MRU MUR MVR MWK MXN MYR MZN NAD NGN NIO NOK NPR NZD OMR PAB PEN PGK PHP PKR PLN PYG QAR RON RSD RUB RWF SAR SBD SCR SDG SEK SGD SHP SLE SLL SOS SRD SSP STN SVC SYP SZL THB TJS TMT TND TOP TRY TTD TWD TZS UAH UGX USD UYU UZS VES VND VUV WST XAF XCD XCG XDR XOF XPF XSU YER ZAR ZMW ZWG ZWL'''.split())
# These four components use applyWeight; the v9 component path rounds weights.
FRACTIONAL_WEIGHT = frozenset({'Text', 'Row', 'Column', 'Button'})


def component_groups(messages):
    for message in messages:
        for operation in ('createSurface', 'updateComponents'):
            if 'components' in message.get(operation, {}):
                yield message[operation]['components']


def shared_components(messages, changes):
    """V2: reject silent literal saturation and qualify explicit currency codes."""
    from .contracts import resolve
    model = next(m['updateDataModel']['value'] if 'updateDataModel' in m else m['createSurface']['dataModel']
                 for m in messages if 'updateDataModel' in m or 'dataModel' in m.get('createSurface', {}))

    def currency(value, pointer):
        if isinstance(value, dict):
            if value.get('call') == 'formatCurrency':
                args = value.get('args', {})
                if not isinstance(args, dict):
                    raise InputError(pointer + ': formatCurrency.args must be an object')
                code = args.get('currency')
                bound = isinstance(code, dict)
                deferred = False
                if bound and set(code) == {'path'}:
                    code = resolve(model, code['path'])
                elif bound and 'call' in code:
                    changes.append({'kind': 'currency-expression-runtime-validation', 'pointer': pointer,
                                    'message': 'Currency expression is preserved; future runtime values require qualification.'})
                    deferred = True
                if not deferred:
                    if not isinstance(code, str) or not re.fullmatch(r'[A-Za-z]{3}', code):
                        raise InputError(pointer + ': currency requires an explicit three-letter code, not an ambiguous symbol')
                    if code.upper() not in QUALIFIED_CURRENCIES:
                        raise InputError(pointer + ': currency code is outside the qualified local registry: ' + code)
                    if not bound and code != code.upper():
                        args['currency'] = code.upper()
                        changes.append({'kind': 'currency-code-uppercase', 'pointer': pointer, 'before': code, 'after': code.upper()})
            for key, child in value.items():
                currency(child, pointer + '/' + key)
        elif isinstance(value, list):
            for index, child in enumerate(value):
                currency(child, pointer + '/' + str(index))

    for group in component_groups(messages):
        for node in group:
            ident = node['id']
            if node['component'] == 'ProgressBar':
                value = node.get('value')
                if isinstance(value, dict) and set(value) == {'path'} or isinstance(value, dict) and 'call' in value:
                    changes.append({'kind': 'bound-progress-runtime-range', 'componentId': ident,
                                    'message': 'Binding preserved; the renderer restricts resolved values to 0–100.'})
                elif type(value) not in (int, float) or not math.isfinite(value) or not 0 <= value <= 100:
                    raise InputError(ident + ': literal ProgressBar.value must be finite and between 0 and 100; no silent clamping')
                elif 0 < value <= 1:
                    changes.append({'kind': 'native-progress-unit-review', 'componentId': ident, 'value': value,
                                    'unit': 'percent', 'rewritten': False})
            currency(node, '/' + ident)


def audit_graph(messages):
    """Fail before delivery when the pinned translator cannot retain a weight."""
    for group in component_groups(messages):
        for node in group:
            if 'weight' not in node:
                continue
            weight = node['weight']
            if type(weight) not in (int, float) or not math.isfinite(weight) or weight <= 0:
                raise InputError(str(node.get('id')) + ': weight must be positive and finite; omit it for no growth')
            if node['component'] not in FRACTIONAL_WEIGHT and weight != int(weight):
                raise InputError(str(node.get('id')) + ': fractional weight is rounded by the qualified translator for ' + node['component'])


def visible_field_labels(messages, host, changes):
    """Supply a host label only when a control has no adjacent authored label.

    Keep authored parent direction and control identity. Unlike the historical
    repair profile, this does not convert Tags or change any authored Row.
    """
    from .contracts import child_slots, children
    owners = list(component_groups(messages))
    nodes = [n for owner in owners for n in owner]
    by_id = {n['id']: n for n in nodes}
    for field, definition in host['fields'].items():
        controls = [n for n in nodes if n.get('value') == {'path': host['fieldRoles'][field]}
                    and n['component'] in ('NumberInput', 'ChoicePicker', 'Switch', 'DateTimeInput')]
        for control in controls:
            ident = control['id']; label = definition['label']
            parents = [n for n in nodes if ident in children(n)]
            if len(parents) != 1:
                raise InputError('A labeled control requires exactly one parent: ' + ident)
            parent = parents[0]; siblings = children(parent); index = siblings.index(ident)
            neighbors = [by_id[siblings[i]] for i in (index - 1, index + 1) if 0 <= i < len(siblings)]
            def matches(node):
                text = node.get('text')
                return (node['component'] == 'Text' and isinstance(text, str)
                        and node.get('visible', True) is True
                        and (text == label or any(text.startswith(label + c) for c in ('(', '（', ':', '：'))))
            if any(matches(n) for n in neighbors):
                continue
            label_id, wrapper_id = ident + '__visible_label', ident + '__visible_field'
            if label_id in by_id or wrapper_id in by_id:
                raise InputError('Generated field label identity collides: ' + ident)
            wrapper = {'id': wrapper_id, 'component': 'Column', 'gap': 6, 'children': [label_id, ident]}
            if 'visible' in control:
                wrapper['visible'] = copy.deepcopy(control['visible'])
            if 'weight' in control:
                wrapper['weight'] = control.pop('weight')
            text_node = {'id': label_id, 'component': 'Text', 'text': label, 'maxLine': max(3, len(label) + 1)}
            slot_owner, slot_key = next((owner, key) for owner, key in child_slots(parent)
                                        if owner[key] == ident)
            slot_owner[slot_key] = wrapper_id
            owner = next(o for o in owners if control in o)
            owner.extend([wrapper, text_node]); by_id.update({wrapper_id: wrapper, label_id: text_node})
            changes.append({'kind': 'host-visible-field-label', 'field': field, 'componentId': ident,
                            'wrapperId': wrapper_id, 'labelId': label_id,
                            'parentDirectionPreserved': parent['component']})
