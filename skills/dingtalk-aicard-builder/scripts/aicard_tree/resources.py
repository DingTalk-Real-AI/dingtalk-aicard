"""Package-local resource and validator identity."""
from functools import lru_cache
from pathlib import Path

import aicard_lint as validator

from .core import digest, file_hashes, loads

SCRIPTS = Path(__file__).resolve().parents[1]
SKILL = SCRIPTS.parent
PROTOCOL = SCRIPTS / 'protocol'


@lru_cache(maxsize=1)
def protocol():
    result = validator.Protocol(str(PROTOCOL), str(SCRIPTS / 'a2ui-validation-rules.json'))
    result.schema_engine.self_check()
    return result


@lru_cache(maxsize=128)
def component_slots(component):
    """Merge native child slots with references inherited via shared property schemas.

    The identity of a node is never a child. Keep ChildList terminal, including
    when the schema also describes its array and template alternatives.
    """
    spec = protocol()
    paths = dict(spec.ref_paths(component))
    for field, (shape, shard) in spec.component_props(component)['props'].items():
        if field == 'id' or (field,) in paths or not isinstance(shape, dict):
            continue
        ref = shape.get('$ref')
        if not ref:
            continue
        definition, _ = spec.deref(ref, shard)
        for path, mode in spec._scan_refs(definition, (field,)):
            paths.setdefault(path, mode)
    lists = [path for path, mode in paths.items() if mode == 'list']
    return tuple((path, mode) for path, mode in paths.items()
                 if not any(len(path) > len(parent) and path[:len(parent)] == parent for parent in lists))


def validate(messages, *, preflight_mode='new-card', fragment=False):
    spec = protocol()
    diagnostics, metrics = validator.lint(messages, spec, fragment=fragment)
    valid = not any(item['severity'] == 'error' for item in diagnostics)
    preflight = validator.preflight(messages, spec, preflight_mode) if valid and preflight_mode != 'none' else None
    return {'valid': valid and (preflight is None or preflight['valid']), 'schemaValid': valid,
            'diagnostics': diagnostics, 'metrics': metrics, 'preflight': preflight,
            'renderingVerified': False}


def identity():
    files = file_hashes(SKILL)
    manifest_path = SKILL / 'PACKAGE.json'
    if manifest_path.is_file():
        manifest = loads(manifest_path.read_text(encoding='utf-8'))
        files.pop('PACKAGE.json')
        if manifest.get('files') != files:
            raise RuntimeError('Package file manifest does not match installed resources')
    return {
        'packageSha256': digest(files),
        'compilerSha256': digest({k: v for k, v in files.items()
                                  if k.startswith('scripts/' + Path(__file__).parent.name + '/')}),
        'protocolSha256': digest(file_hashes(PROTOCOL)),
        'validatorSha256': digest({k: files[k] for k in (
            'scripts/aicard_lint.py', 'scripts/a2ui-validation-rules.json', 'scripts/unicode-xid.json')}),
        'actionContractSha256': digest(file_hashes(SCRIPTS / 'a2ui_contracts')),
    }
