"""Cross-package validation for shipped Tree templates and offline compilation."""
import glob
import importlib.util
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest

import builder_templates

ROOT = Path(__file__).resolve().parents[1]
BUILDER = ROOT / 'skills/dingtalk-aicard-builder'
PEER = ROOT / 'skills/dingtalk-aicard'

def load(name, path):
    """Each Skill's validator under its own module name, so both run in one process."""
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def walk(value):
    yield value
    if isinstance(value, dict):
        for item in value.values():
            yield from walk(item)
    elif isinstance(value, list):
        for item in value:
            yield from walk(item)


def capabilities(messages):
    """What a card can do, independent of its markup, layout and copy."""
    nodes = [c for m in messages for c in m.get('updateComponents', {}).get('components', []) + m.get('createSurface', {}).get('components', [])]
    found = set()
    for node in nodes:
        found.add('component:' + node['component'])
        for field in node:
            if field not in ('id', 'component'):
                found.add('field:%s.%s' % (node['component'], field))
    for value in walk(nodes):
        if isinstance(value, dict):
            if isinstance(value.get('call'), str):
                found.add('call:' + value['call'])
            if isinstance(value.get('event'), dict) and 'name' in value['event']:
                found.add('event:' + value['event']['name'])
    return found


class PeerParityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ours = load('tree_skill_lint', BUILDER / 'scripts/aicard_lint.py')
        cls.theirs = load('peer_skill_lint', PEER / 'scripts/aicard_lint.py')
        cls.our_protocol = cls.ours.Protocol(str(BUILDER / 'scripts/protocol'))
        cls.their_protocol = cls.theirs.Protocol(str(PEER / 'references/protocol'))

    def test_both_skills_carry_the_same_protocol(self):
        for path in sorted((PEER / 'references/protocol').iterdir()):
            if path.is_file() and path.name != 'README.md':
                self.assertEqual((BUILDER / 'scripts/protocol' / path.name).read_bytes(), path.read_bytes(), path.name)

    def test_both_validators_reach_the_same_verdict_on_every_fixture(self):
        files = sorted(glob.glob(str(ROOT / 'shared/fixtures/**/*.json'), recursive=True)) + sorted(glob.glob(str(ROOT / 'spec/examples/*.json')))
        files += sorted(glob.glob(str(PEER / 'references/templates/*/a2ui.json')))
        self.assertGreater(len(files), 60)
        def verdict(module, protocol, payload, mode):
            diagnostics, _ = module.lint(payload, protocol, fragment=mode == 'fragment')
            result = [(d['severity'], d.get('code'), d.get('pointer')) for d in diagnostics]
            if mode in ('new-card', 'resources') and not any(d['severity'] == 'error' for d in diagnostics):
                checked = module.preflight(payload, protocol, mode)
                result.append((checked['valid'], [(d.get('code'), d.get('pointer')) for d in checked.get('diagnostics', [])]))
            return result
        for name in files:
            payload = json.loads(Path(name).read_text(encoding='utf-8'))
            for mode in (None, 'new-card', 'resources', 'fragment'):
                with self.subTest(file=Path(name).name, mode=mode):
                    self.assertEqual(verdict(self.ours, self.our_protocol, payload, mode), verdict(self.theirs, self.their_protocol, payload, mode))

    def test_every_validator_option_is_available_in_the_tree_skill(self):
        for script in ('aicard_lint.py', 'aicard_contrast.py', 'setup_env.py'):
            ours = (BUILDER / 'scripts' / script).read_text(encoding='utf-8')
            for option in re.findall(r"add_argument\(\s*['\"](-[-\w]+)", (PEER / 'scripts' / script).read_text(encoding='utf-8')):
                self.assertIn(option, ours, script)

    def test_inventory_matches_explain_call_sites(self):
        cli = [sys.executable, '-IB', str(BUILDER / 'scripts/tree_aicard.py')]
        inventory = json.loads(subprocess.check_output([*cli, 'inventory']))
        functions = {f['id']: f['kind'] for f in inventory['functions']}
        for name, kind, host in [('setData', 'effect', False), ('showToast', 'effect', True),
                                 ('openUrl', 'effect', False), ('add', 'expression', False)]:
            with self.subTest(name=name):
                detail = json.loads(subprocess.check_output([*cli, 'explain', name]))
                self.assertEqual(functions['function.' + name], kind)
                self.assertEqual(detail['usage'], 'action.functionCall' if kind == 'effect' else 'value expression')
                self.assertEqual(detail['hostAction'], host)

    def test_template_projection_round_trip(self):
        # A matching directory name identifies a shared capability example.
        # Each Skill owns its own layout and sample values.
        templates = BUILDER / 'references/templates'
        indexed = builder_templates.indexed(BUILDER)
        self.assertEqual(set(indexed), {p.parent for p in templates.glob('*/layout.json')})
        self.assertFalse(list(templates.glob('*/a2ui.json')))
        with tempfile.TemporaryDirectory() as tmp:
            for template in indexed:
                with self.subTest(template=template.name):
                    compiled = builder_templates.compile_template(BUILDER, template, Path(tmp) / template.name)
                    peer = PEER / 'references/templates' / template.name / 'a2ui.json'
                    if peer.is_file():
                        self.assertFalse(capabilities(json.loads(peer.read_bytes())) - capabilities(compiled))

    def test_set_data_requires_action_grant_and_is_recorded_in_author_policy(self):
        cli = [sys.executable, '-IB', str(BUILDER / 'scripts/tree_aicard.py')]
        layout = {
            'schema': 'aicard-keyed-layout/v1',
            'document': {
                'component': 'Column',
                'key': 'body',
                'children': [{
                    'component': 'Button',
                    'key': 'toggle',
                    'action': {'functionCall': {'call': 'setData', 'args': {'path': '/expanded', 'value': True}}},
                    'child': {'component': 'Text', 'key': 'label', 'text': 'Toggle'},
                }],
            },
        }
        with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
            work = Path(tmp)
            layout_path = work / 'layout.json'
            data_path = work / 'data.json'
            layout_path.write_text(json.dumps(layout), encoding='utf-8')
            data_path.write_text(json.dumps({'expanded': False}), encoding='utf-8')
            denied = subprocess.run(
                [*cli, 'compile-keyed', '--input', str(layout_path), '--data', str(data_path),
                 '--out', str(work / 'denied')],
                capture_output=True, text=True)
            self.assertNotEqual(denied.returncode, 0)
            granted_dir = work / 'granted'
            granted = subprocess.run(
                [*cli, 'compile-keyed', '--input', str(layout_path), '--data', str(data_path),
                 '--trust', 'author', '--out', str(granted_dir)],
                capture_output=True, text=True)
            self.assertEqual(granted.returncode, 0, granted.stdout + granted.stderr)
            policy = json.loads((granted_dir / 'author-policy.json').read_text(encoding='utf-8'))
            self.assertEqual(len(policy.get('actions', [])), 1)


if __name__ == '__main__':
    unittest.main()
