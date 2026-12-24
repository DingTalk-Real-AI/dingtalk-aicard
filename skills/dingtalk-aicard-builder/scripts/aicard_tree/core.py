# Copyright 2026 Alibaba Group
# Licensed under the Apache License, Version 2.0.
"""Frozen contracts, strict source parsing and independent offline validation."""
import copy
import hashlib
import json
import math
from pathlib import Path


from a2ui_contracts import ContractError as InputError


def loads(text):
    def pairs(items):
        result = {}
        for key, value in items:
            if key in result:
                raise InputError(f'Duplicate JSON key: {key}')
            result[key] = value
        return result
    def constant(value):
        raise InputError(f'Non-finite JSON value: {value}')
    def number(value):
        result = float(value)
        if not math.isfinite(result):
            raise InputError(f'Non-finite JSON number: {value}')
        return result
    return json.loads(text, object_pairs_hook=pairs, parse_constant=constant, parse_float=number)


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True,
                      separators=(',', ':'), allow_nan=False)


def digest_bytes(value):
    return hashlib.sha256(value).hexdigest()


def digest(value):
    return digest_bytes(canonical(value).encode())


def write_json(path, value):
    Path(path).write_text(json.dumps(value, ensure_ascii=False, indent=2,
                                    allow_nan=False) + '\n', encoding='utf-8')


def file_hashes(root):
    root = Path(root)
    return {p.relative_to(root).as_posix(): digest_bytes(p.read_bytes())
            for p in sorted(root.rglob('*')) if p.is_file()
            and '__pycache__' not in p.parts and p.suffix != '.pyc' and p.name != '.DS_Store'}


def wrap_components(components, host, catalog):
    if not isinstance(components, list) or not components:
        raise InputError('The components arm requires a nonempty JSON array')
    if any(not isinstance(c, dict) or 'component' not in c for c in components):
        raise InputError('Every array entry must be a native component object')
    return copy.deepcopy([
        {'version': 'v1.0', 'createSurface': {
            'surfaceId': host['surfaceId'], 'catalogId': catalog}},
        {'version': 'v1.0', 'updateDataModel': {
            'surfaceId': host['surfaceId'], 'path': '/', 'value': host['dataModel']}},
        {'version': 'v1.0', 'updateComponents': {
            'surfaceId': host['surfaceId'], 'components': components}},
    ])
