# Copyright 2026 Alibaba Group
# Licensed under the Apache License, Version 2.0.
"""Check indexed Builder examples locally and compile them with the packaged CLI."""
import json
import math
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory

FILES = ('layout.json', 'example.data.json', 'data.schema.json')


def indexed(skill):
    root = skill / 'references/templates'
    index = (root / 'README.md').read_text(encoding='utf-8')
    names = re.findall(r'\]\(([a-z0-9_-]+)/layout\.json\)', index)
    if not names or len(names) != len(set(names)):
        raise ValueError('Expected unique layout links in the Builder template index')
    return [root / name for name in names]


def read_json(path):
    def unique_keys(pairs):
        result = dict(pairs)
        if len(result) != len(pairs):
            raise ValueError('Duplicate JSON key')
        return result

    def finite(value):
        number = float(value)
        if not math.isfinite(number):
            raise ValueError('Non-finite JSON number')
        return number

    try:
        return json.loads(path.read_bytes(), object_pairs_hook=unique_keys,
                          parse_float=finite, parse_constant=finite)
    except (ValueError, RecursionError) as error:
        raise ValueError(f'{path}: invalid JSON') from error


def check_inputs(template):
    """Check the source envelope and validate examples without remote schema retrieval."""
    try:
        from jsonschema import Draft202012Validator, exceptions
        from referencing import Registry
        from referencing.exceptions import Unresolvable
    except ImportError as error:
        raise ValueError('Use an existing Python environment with the Builder validator requirements: '
                         + str(error)) from error

    layout = read_json(template / 'layout.json')
    if (not isinstance(layout, dict) or set(layout) != {'schema', 'document'}
            or not isinstance(layout['schema'], str) or not isinstance(layout['document'], dict)):
        raise ValueError(f'{template}/layout.json: expected a keyed layout document')
    schema = read_json(template / 'data.schema.json')
    example = read_json(template / 'example.data.json')
    try:
        Draft202012Validator.check_schema(schema)
        Draft202012Validator(schema, registry=Registry()).validate(example)
    except (exceptions.SchemaError, exceptions.ValidationError, Unresolvable, RecursionError) as error:
        raise ValueError(f'{template}: invalid data.schema.json or incompatible example.data.json') from error


def compile_template(skill, template, destination):
    """Validate a complete offline draft before accepting a distribution."""
    check_inputs(template)
    try:
        proc = subprocess.run(
            [sys.executable, '-IB', str(skill / 'scripts/tree_aicard.py'), 'compile-keyed',
             '--input', str(template / 'layout.json'), '--data', str(template / 'example.data.json'),
             '--trust', 'author', '--strict-quality', '--out', str(destination)],
            cwd=destination.parent, capture_output=True, timeout=30)
    except subprocess.TimeoutExpired as error:
        raise ValueError(f'{template.name}: template compilation timed out') from error
    if proc.returncode:
        detail = (proc.stdout or proc.stderr).decode('utf-8', errors='replace')[:500]
        raise ValueError(f'{template.name}: strict template compilation failed: {detail}')
    card_path = destination / 'card.a2ui.json'
    try:
        lint_proc = subprocess.run(
            [sys.executable, '-IB', str(skill / 'scripts/tree_aicard.py'), 'lint',
             '--file', str(card_path), '--preflight', 'new-card'],
            cwd=destination.parent, capture_output=True, timeout=30)
    except subprocess.TimeoutExpired as error:
        raise ValueError(f'{template.name}: template preflight timed out') from error
    if lint_proc.returncode:
        detail = (lint_proc.stdout or lint_proc.stderr).decode('utf-8', errors='replace')[:500]
        raise ValueError(f'{template.name}: template new-card preflight failed: {detail}')
    return json.loads(card_path.read_bytes())


def compile_all(skill, workspace):
    """Exercise the actual offline CLI in isolation, without publishing its output."""
    with TemporaryDirectory(prefix='builder-templates-', dir=workspace) as work:
        for template in indexed(skill):
            compile_template(skill, template, Path(work) / template.name)
