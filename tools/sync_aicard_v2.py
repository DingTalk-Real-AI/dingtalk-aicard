#!/usr/bin/env python3
# Copyright 2026 Alibaba Group
# Licensed under the Apache License, Version 2.0.
"""Refresh only shared resources in the standalone Builder."""
import argparse
import json
import os
from pathlib import Path
import sys

import builder_templates
import skill_catalog
from builder_protocol_resources import (
    RULES_SOURCE, SKILL_PROTOCOL_FILES, builder_resources, check_protocol_directory,
    use_runtime_protocol, validator_resources,
)

ROOT = Path(__file__).resolve().parents[1]
BUILDER = ROOT / 'skills/dingtalk-aicard-builder'
NATIVE = ROOT / 'skills/dingtalk-aicard'
MODULES = (
    '__init__', 'bundle', 'capability', 'charts', 'cli', 'compiler', 'contracts', 'core',
    'data_patch', 'display_policy', 'envelope', 'form_contract', 'guidance', 'guidance_common',
    'identity', 'keyed_layout', 'layout_fidelity', 'limits', 'lowering', 'partial_compile',
    'plan_checks', 'resources', 'starter', 'state', 'transitions', 'update_plan', 'update_validation',
)
OWNED = {
    'LICENSE', 'NOTICE', 'SKILL.md', 'README.md', 'agents/openai.yaml',
    'scripts/tree_aicard.py', 'scripts/requirements.txt',
    *{'scripts/aicard_tree/' + name + '.py' for name in MODULES},
    *{'references/' + name + '.md' for name in (
        'authoring', 'chart', 'design', 'legacy-authoring', 'lifecycle',
        'quickstart', 'templates/README',
        'patterns/content', 'patterns/detail', 'patterns/form', 'patterns/progress', 'patterns/report',
    )},
}


def owned_files(skill):
    """Only indexed templates enter the package. Never infer ownership from a directory scan."""
    return OWNED | {(template / leaf).relative_to(skill).as_posix()
                    for template in builder_templates.indexed(skill) for leaf in builder_templates.FILES}


CATALOG = {'references/catalog/' + name + '.md' for name in ('components', 'functions', 'tokens')}


def read_source(path):
    """Validate the selected source path before reading any asset bytes."""
    parents = list(path.relative_to(ROOT).parents)
    for relative in reversed(parents):
        if (ROOT / relative).is_symlink():
            raise ValueError('Shared source cannot contain symlinks: ' + str(ROOT / relative))
    if path.is_symlink() or not path.is_file():
        raise ValueError('Shared source must be a regular file: ' + str(path))
    return path.read_bytes()


def shared_resources():
    """Read shared assets directly from their protocol, contract and offline JSON owners."""
    scripts = {**builder_resources(ROOT), **validator_resources(ROOT)}
    files = {'scripts/' + name: data for name, data in scripts.items()}
    refs = NATIVE / 'references'
    names = ['chart-presets.json', 'index/components.md', 'index/functions.md', 'index/tokens.md',
             'protocol/examples/README.md']
    names.extend('protocol/' + name for name in SKILL_PROTOCOL_FILES)
    names.extend('protocol/examples/' + p.name for p in sorted((ROOT / 'spec/examples').glob('*.json')))
    files.update({'references/' + name: read_source(refs / name) for name in names})
    use_runtime_protocol(files)
    return files


def expected():
    files = shared_resources()

    # Use the input validator and contracts even when the generated copies are missing.
    sys.path[:0] = [str(ROOT / 'shared'), str(NATIVE / 'scripts'), str(BUILDER / 'scripts')]
    try:
        from aicard_lint import Protocol, explain
        from aicard_tree.guidance_common import COLOR_GUIDANCE
        protocol = Protocol(str(ROOT / 'spec'), str(ROOT / RULES_SOURCE))
        catalog = skill_catalog.build(protocol, 'Tree', explain=explain, color_guidance=COLOR_GUIDANCE)
    finally:
        del sys.path[:3]
    rendered = {'references/catalog/' + name: data.encode() for name, data in catalog.items()}
    if rendered.keys() != CATALOG:
        raise ValueError('Unexpected Builder catalog file set')
    files.update(rendered)
    return files


def inventory():
    """Check source ownership before importing Builder modules or writing derived files."""
    if BUILDER.is_symlink():
        raise ValueError('Unexpected Builder symlink')
    check_protocol_directory(BUILDER / 'scripts', builder_resources(ROOT))
    actual = set()
    for path in BUILDER.rglob('*'):
        name = path.relative_to(BUILDER).as_posix()
        if path.is_symlink():
            raise ValueError('Unexpected Builder symlink: ' + name)
        if path.is_file() and not {'__pycache__', '.DS_Store'}.intersection(path.parts) and path.suffix not in {'.pyc', '.pyo'}:
            actual.add(name)
    sources = owned_files(BUILDER)
    if sources - actual:
        raise ValueError('Missing Builder sources: ' + ', '.join(sorted(sources - actual)))
    files = expected()
    if sources.intersection(files):
        raise ValueError('Generated resources overlap Builder sources')
    extra = actual - sources - files.keys()
    if extra:
        raise ValueError('Unmanaged Builder path preserved: ' + ', '.join(sorted(extra)))
    stale = [name for name, data in files.items()
             if name not in actual or (BUILDER / name).read_bytes() != data]
    return sources, files, stale


def distribution():
    sources, files, stale = inventory()
    if stale:
        raise ValueError('Stale Builder resources: ' + ', '.join(stale))
    return sorted(sources | files.keys())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true')
    args = parser.parse_args()
    sources, files, stale = inventory()
    if args.check and not stale:
        builder_templates.compile_all(BUILDER, os.environ.get("TMPDIR") or ROOT)
    else:
        # A refresh must be able to repair a missing validator or protocol.
        for template in builder_templates.indexed(BUILDER):
            builder_templates.check_inputs(template)
    if not args.check:
        for name in stale:
            path = BUILDER / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(files[name])
    print(json.dumps({'owned': len(sources), 'checked' if args.check else 'generated': len(files), 'changed': stale}))
    return int(args.check and bool(stale))


if __name__ == '__main__':
    raise SystemExit(main())
