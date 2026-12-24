"""Bounds for untrusted JSON values."""
import json
import math

from .core import InputError

MAX_SOURCE_BYTES = 1048576
MAX_JSON_DEPTH = 32
MAX_COMPONENT_DEPTH = 32
# A component edge may include a property, array index and nested child slot.
# Native values are checked again after lowering, with the original wire limits.
MAX_LAYOUT_DEPTH = MAX_JSON_DEPTH + MAX_COMPONENT_DEPTH * 3
# Session envelopes contain independently bounded wire history, state, layout
# and identity/provenance. Never apply this budget to arbitrary author input.
MAX_SESSION_BYTES = 4 * MAX_SOURCE_BYTES


def _check_json_limits(value, max_depth=MAX_JSON_DEPTH):
    """Bound arbitrary property JSON as well as the component tree."""
    pending = [(value, 0)]
    count = 0
    while pending:
        item, depth = pending.pop()
        count += 1
        if depth > max_depth or count > 65536:
            raise InputError('Property JSON exceeds the depth or value-count limit')
        if isinstance(item, float) and not math.isfinite(item):
            raise InputError('Non-finite JSON value')
        if type(item) is int and abs(item) > 9007199254740991:
            raise InputError('JSON integer exceeds the interoperable safe range')
        if isinstance(item, dict):
            pending.extend((v, depth + 1) for v in item.values())
        elif isinstance(item, list):
            pending.extend((v, depth + 1) for v in item)


def check_document(value, role):
    if role == 'session' and isinstance(value, dict):
        sections = {'original', 'native', 'layoutSource', 'sourceMap', 'keys'}
        _check_json_limits({k: v for k, v in value.items() if k not in sections})
        for key in sections:
            _check_json_limits(value.get(key), MAX_LAYOUT_DEPTH if key == 'layoutSource' else MAX_JSON_DEPTH + 3)
    elif role in ('layout', 'update'):
        _check_json_limits(value, MAX_LAYOUT_DEPTH + 4)
    else:
        _check_json_limits(value)


def reusable_json(value, role):
    # Enforce the reader contract before publishing reusable artifacts.
    check_document(value, role)
    raw = (json.dumps(value, ensure_ascii=False, separators=(',', ':'), allow_nan=False) + '\n').encode()
    budget = MAX_SESSION_BYTES if role == 'session' else MAX_SOURCE_BYTES
    if len(raw) > budget:
        raise InputError(f'Generated {role} exceeds the corresponding reader budget')
    return raw
