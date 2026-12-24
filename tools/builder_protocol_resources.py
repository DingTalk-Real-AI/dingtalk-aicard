# Copyright 2026 Alibaba Group
# Licensed under the Apache License, Version 2.0.

"""The public protocol and supplementary rules shipped with the Builder validator."""
from pathlib import Path
import posixpath
import re


SCHEMA_FILES = (
    'catalog-components-common.json', 'catalog-components-composition.json',
    'catalog-components-inputs.json', 'catalog-components-specialized.json',
    'catalog-functions-core.json', 'catalog-functions-expressions.json',
    'catalog-functions-host-actions.json', 'common-types-basic.json',
    'common-types-extended.json', 'common-types-visual.json', 'agent-to-renderer.json',
)
ATTRIBUTION_FILES = ('LICENSE', 'NOTICE')
SKILL_PROTOCOL_FILES = (*SCHEMA_FILES, *ATTRIBUTION_FILES)
PROTOCOL_FILES = (*SCHEMA_FILES, 'README.md', *ATTRIBUTION_FILES)
RULES_NAME = 'a2ui-validation-rules.json'
RULES_SOURCE = Path('skills/dingtalk-aicard/scripts') / RULES_NAME
BUILDER_SCRIPTS = Path('skills/dingtalk-aicard-builder/scripts')


def builder_resources(root):
    """Return the authoritative bytes indexed by their path inside Builder scripts/."""
    files = {'protocol/' + name: (root / 'spec' / name).read_bytes()
             for name in SKILL_PROTOCOL_FILES}
    files[RULES_NAME] = (root / RULES_SOURCE).read_bytes()
    return files


def use_runtime_protocol(files):
    """Keep one validated snapshot and point the guides to it. Examples stay in place."""
    paths = {'references/protocol/' + name: 'scripts/protocol/' + name for name in SKILL_PROTOCOL_FILES}
    for reference, runtime in paths.items():
        if reference not in files:
            continue
        if files[reference] != files.get(runtime):
            raise ValueError('Missing or conflicting runtime protocol resource: ' + runtime)
        del files[reference]

    for name, data in files.items():
        if not name.endswith('.md') or b'protocol/' not in data:
            continue
        parent = posixpath.dirname(name)

        def redirect(match):
            target = posixpath.normpath(posixpath.join(parent, match[1]))
            if target not in paths:
                return match[0]
            return '](' + posixpath.relpath(paths[target], parent)

        text = data.decode().replace('`references/protocol/`', '`scripts/protocol/`')
        files[name] = re.sub(r'\]\(([^()\s?#]+)', redirect, text).encode()


def check_protocol_directory(scripts, expected):
    """Refuse to ship or discard files outside the registered protocol snapshot."""
    protocol = scripts / 'protocol'
    for path in (scripts, protocol, scripts / RULES_NAME):
        if path.is_symlink():
            raise ValueError('Unexpected symbolic link: ' + str(path))
    if not protocol.exists():
        return
    unexpected = [p for p in protocol.iterdir() if p.name != '.DS_Store' and
                  (p.is_symlink() or not p.is_file() or 'protocol/' + p.name not in expected)]
    if unexpected:
        raise ValueError('Unregistered Builder protocol resources: ' + ', '.join(map(str, sorted(unexpected))))


def verify_builder_resources(scripts, expected):
    """Check the exact file set and bytes consumed by the distributed validator."""
    check_protocol_directory(scripts, expected)
    drifted = [name for name, data in expected.items()
               if not (scripts / name).is_file() or (scripts / name).read_bytes() != data]
    if drifted:
        raise ValueError('Builder validator resources differ from their sources: ' +
                         ', '.join(drifted) + '. Run tools/sync_aicard_v2.py first.')


def validator_resources(root):
    """Adapt shared contracts and the offline validator to a package-local protocol."""
    files = {}
    for name in ('__init__.py', 'actions.py', 'fields.py', 'rules.py', 'wire.py'):
        files['a2ui_contracts/' + name] = (root / 'shared/a2ui_contracts' / name).read_bytes()
    native = root / 'skills/dingtalk-aicard/scripts'
    for name in ('aicard_lint.py', 'aicard_contrast.py', 'setup_env.py', 'unicode-xid.json'):
        files[name] = (native / name).read_bytes()
    files['aicard_lint.py'] = files['aicard_lint.py'].replace(
        b'os.environ.get("AICARD_PROTOCOL_DIR") or os.path.join(HERE, "..", "references", "protocol")',
        b'os.path.join(HERE, "protocol")').replace(
        b'os.environ.get("AICARD_VALIDATION_RULES") or os.path.join(HERE, "a2ui-validation-rules.json")',
        b'os.path.join(HERE, "a2ui-validation-rules.json")')
    files['setup_env.py'] = files['setup_env.py'].replace(
        b'OWNER = "dingtalk-aicard"', b'OWNER = "dingtalk-aicard-keyed"').replace(
        b"HERE.parent / 'references/protocol'", b"HERE / 'protocol'")
    return files
