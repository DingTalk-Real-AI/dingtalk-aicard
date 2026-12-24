"""Typed field contracts and qualified native checks.

Length uses UTF-16 code units. Precision, calendar validity, choice membership
and control-specific JSON shapes remain authoritative server constraints.
"""
import copy
from datetime import date, datetime
from decimal import Decimal
import math
import re

from . import ContractError, canonical

TYPES = {'string', 'integer', 'number', 'boolean', 'choice[]', 'date', 'datetime', 'json'}
# Other catalog controls may render in v4, but their authenticated callback
# schemas require a separately qualified adapter. JSON is not a bypass.
CONTROL_SHAPES = {'InputList': 'string-list'}
# Qualified SDK beta.108 / translator beta.105 renders and edits 20 rows.
# This adapter limit is not a new restriction in the public protocol Schema.
INPUT_LIST_MAX_ITEMS = 20
JS_WHITESPACE = '\u0009\u000a\u000b\u000c\u000d\u0020\u00a0\u1680\u2000\u2001\u2002\u2003\u2004\u2005\u2006\u2007\u2008\u2009\u200a\u2028\u2029\u202f\u205f\u3000\ufeff'


def nonblank(value):
    return isinstance(value, str) and bool(value.strip(JS_WHITESPACE))


def utf16_length(value):
    return len(value.encode('utf-16-le', errors='surrogatepass')) // 2


def finite(value):
    try:
        return type(value) in (int, float) and math.isfinite(value) and (type(value) is not int or abs(value) <= 9007199254740991)
    except OverflowError:
        return False


def validate_definitions(fields, paths=None):
    if not isinstance(fields, dict) or len(fields) > 128:
        raise ContractError('Fields must be a bounded object')
    if paths is not None:
        if not isinstance(paths, dict) or set(paths) != set(fields):
            raise ContractError('Field and path registries differ')
        values = list(paths.values())
        if any(not isinstance(p, str) or not p.startswith('/') or p == '/' or len(p.split('/')) > 65 or re.search(r'~(?![01])', p) for p in values):
            raise ContractError('Invalid field JSON Pointer')
        if any(a == b or a.startswith(b + '/') or b.startswith(a + '/') for i, a in enumerate(values) for b in values[i + 1:]):
            raise ContractError('Field paths must be distinct and non-overlapping')
    for name, field in fields.items():
        if not isinstance(name, str) or not re.fullmatch(r'[A-Za-z][A-Za-z0-9_]{0,63}', name):
            raise ContractError('Fields require local names')
        if not isinstance(field, dict) or not {'type', 'label', 'initial'} <= set(field):
            raise ContractError('Each field requires type, label and initial')
        kind = field['type']
        if not isinstance(kind, str) or kind not in TYPES or not isinstance(field['label'], str) or not field['label'].strip():
            raise ContractError('Unsupported field type or empty label: ' + name)
        allowed = {'type', 'label', 'initial', 'required'}
        allowed |= {'minimum', 'maximum', 'precision'} if kind in ('integer', 'number') else set()
        allowed |= {'minLength', 'maxLength', 'pattern'} if kind == 'string' else set()
        allowed |= {'options', 'minItems', 'maxItems'} if kind == 'choice[]' else set()
        allowed |= {'control'} if kind == 'json' else set()
        allowed |= {'wireFormat', 'timezone'} if kind == 'datetime' else set()
        if set(field) - allowed:
            raise ContractError('Unsupported field constraint for ' + kind + ': ' + name)
        if kind == 'datetime':
            from .wire import check_datetime_policy
            check_datetime_policy(field)
        if 'required' in field and type(field['required']) is not bool:
            raise ContractError('required must be boolean')
        for key in ('minimum', 'maximum'):
            if key in field and not finite(field[key]):
                raise ContractError('Bounds must be finite numbers')
        for key, high in (('precision', 8), ('minLength', 65536), ('maxLength', 65536), ('minItems', 1000), ('maxItems', 1000)):
            if key in field and (type(field[key]) is not int or not 0 <= field[key] <= high):
                raise ContractError('Invalid constraint: ' + key)
        if kind == 'integer' and field.get('precision', 0) != 0:
            raise ContractError('Integer precision must be zero')
        for low, high in (('minimum', 'maximum'), ('minLength', 'maxLength'), ('minItems', 'maxItems')):
            if low in field and high in field and field[low] > field[high]:
                raise ContractError('Minimum exceeds maximum')
        if kind == 'choice[]':
            options = field.get('options')
            if not isinstance(options, list) or not options or any(not isinstance(o, dict) or set(o) != {'value', 'label'} or any(not isinstance(v, str) for v in o.values()) for o in options):
                raise ContractError('Choice fields require value/label options')
            if len({o['value'] for o in options}) != len(options):
                raise ContractError('Duplicate choice option')
        if kind == 'json' and 'control' in field and field['control'] not in CONTROL_SHAPES:
            raise ContractError('Unknown JSON control shape')
        if 'pattern' in field:
            from .rules import portable_pattern
            portable_pattern(field['pattern'])
        validate_value(name, field, field['initial'], submission=False)


def validate_value(name, field, value, *, submission=True, control=None):
    kind = field['type']
    valid = (kind == 'json' or kind in ('string', 'date', 'datetime') and isinstance(value, str)
             or kind == 'integer' and type(value) is int and finite(value)
             or kind == 'number' and finite(value) or kind == 'boolean' and type(value) is bool
             or kind == 'choice[]' and isinstance(value, list) and all(isinstance(v, str) for v in value))
    if not valid:
        raise ContractError(name + ': field type mismatch')
    try:
        if len(canonical(value).encode()) > 65536:
            raise ContractError(name + ': value is too large')
    except (ValueError, TypeError, RecursionError) as error:
        raise ContractError(name + ': invalid finite JSON value') from error
    if kind == 'json' and (submission or control or field.get('control')):
        validate_control_shape(name, control or field.get('control'), value)
    if not submission:
        return
    if field.get('required') and (value is None or isinstance(value, str) and not nonblank(value) or isinstance(value, (list, dict)) and not value):
        raise ContractError(name + ': a value is required')
    if kind in ('integer', 'number'):
        if value < field.get('minimum', -math.inf) or value > field.get('maximum', math.inf):
            raise ContractError(name + ': outside the allowed range')
        if 'precision' in field:
            decimal = Decimal(str(value)).as_tuple()
            digits = list(decimal.digits); exponent = decimal.exponent
            while digits and digits[-1] == 0:
                digits.pop(); exponent += 1
            if digits and exponent < -field['precision']:
                raise ContractError(name + ': exceeds precision')
    if kind == 'string':
        if not field.get('minLength', 0) <= utf16_length(value) <= field.get('maxLength', 65536):
            raise ContractError(name + ': invalid UTF-16 length')
        if 'pattern' in field:
            from .rules import matches
            if not matches(field['pattern'], value):
                raise ContractError(name + ': invalid format')
    if kind == 'choice[]':
        if len(value) != len(set(value)) or not set(value) <= {o['value'] for o in field['options']}:
            raise ContractError(name + ': duplicate or unknown choice')
        if not field.get('minItems', 0) <= len(value) <= field.get('maxItems', 1000):
            raise ContractError(name + ': invalid choice count')
    if kind in ('date', 'datetime') and value:
        try:
            if kind == 'date':
                if not re.fullmatch(r'\d{4}-\d{2}-\d{2}', value, flags=re.ASCII):
                    raise ValueError()
                date.fromisoformat(value)
            else:
                if not re.fullmatch(r'\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})', value, flags=re.ASCII):
                    raise ValueError()
                if datetime.fromisoformat(value.replace('Z', '+00:00')).utcoffset() is None:
                    raise ValueError()
        except ValueError as error:
            raise ContractError(name + ': expected a valid ISO date or timezone-qualified datetime') from error


def validate_control_shape(name, control, value):
    shape = CONTROL_SHAPES.get(control)
    if shape is None:
        raise ContractError(name + ': JSON submission requires a qualified control shape; currently InputList only')
    valid = isinstance(value, list) and all(isinstance(v, str) for v in value)
    if not valid:
        raise ContractError(name + ': invalid ' + control + ' shape')
    if control == 'InputList' and len(value) > INPUT_LIST_MAX_ITEMS:
        raise ContractError(name + ': InputList exceeds the qualified 20 editable rows')


def field_checks(host, names):
    fields, paths = host['fields'], host['fieldRoles']
    validate_definitions(fields, paths)
    if not isinstance(names, list) or len(set(names)) != len(names) or any(n not in fields for n in names):
        raise ContractError('Check scope must name unique registered fields')
    result = []
    def add(condition, message):
        result.append({'condition': condition, 'message': message})
    for name in names:
        f = fields[name]; value = {'path': paths[name]}; label = f['label']
        if f.get('required'):
            condition = {'call': 'regex', 'args': {'value': value, 'pattern': r'\S'}} if f['type'] in ('string', 'date', 'datetime') else {'call': 'required', 'args': {'value': value}}
            add(condition, label + ': a value is required.')
        if f['type'] in ('integer', 'number'):
            limits = {target: f[source] for source, target in (('minimum', 'min'), ('maximum', 'max')) if source in f}
            if limits:
                add({'call': 'numeric', 'args': {'value': value, **limits}}, label + ': outside the allowed range.')
        if f['type'] == 'string':
            limits = {target: f[source] for source, target in (('minLength', 'min'), ('maxLength', 'max')) if source in f}
            if limits:
                add({'call': 'length', 'args': {'value': value, **limits}}, label + ': invalid text length.')
            if 'pattern' in f:
                add({'call': 'regex', 'args': {'value': value, 'pattern': f['pattern']}}, label + ': invalid format.')
        if f['type'] == 'choice[]':
            limits = {target: f[source] for source, target in (('minItems', 'min'), ('maxItems', 'max')) if source in f and (target == 'max' or f[source] > 0)}
            if limits:
                add({'call': 'numeric', 'args': {'value': {'call': 'getLength', 'args': {'value': value}}, **limits}}, label + ': invalid number of selected options.')
    return copy.deepcopy(result)


def coverage(fields, names):
    return {name: {'client': [key for key in fields[name] if key in ('required', 'minimum', 'maximum', 'minLength', 'maxLength', 'pattern', 'minItems', 'maxItems') and not (key == 'required' and fields[name]['type'] == 'json')],
                   'serverOnly': (['precision'] if 'precision' in fields[name] else [])
                   + (['membership', 'unique'] if fields[name]['type'] == 'choice[]' else [])
                   + (['calendar', 'timezone'] if fields[name]['type'] == 'datetime' else ['calendar'] if fields[name]['type'] == 'date' else [])
                   + (['controlShape'] + (['required'] if fields[name].get('required') else []) if fields[name]['type'] == 'json' else [])}
            for name in names}


def frontend_fields(fields):
    """Project extra shared constraints away only for the frozen syntax frontend.

    The adapter attaches their checks afterward and retains the full contract for
    server validation. This never changes the authoritative field definitions.
    """
    return {name: {key: copy.deepcopy(value) for key, value in spec.items()
                   if key not in ('minLength', 'pattern', 'control', 'wireFormat', 'timezone')}
            for name, spec in fields.items()}
