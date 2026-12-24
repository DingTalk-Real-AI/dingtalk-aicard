#!/usr/bin/env python3
"""Test complete templates as authoring inputs, without a template assembler."""
import copy
import json
from pathlib import Path, PureWindowsPath
from unittest.mock import Mock, patch
import re
from urllib.parse import urlsplit
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / 'skills/dingtalk-aicard/references/templates'
MEDIA = ROOT / 'dev/template-assets'
sys.path.insert(0, str(ROOT / 'skills/dingtalk-aicard/scripts'))
from aicard_lint import Protocol, lint, preflight
from template_resources import component_definitions


def get(data, pointer):
    value = data
    for part in pointer.split('/')[1:]:
        key = part.replace('~1', '/').replace('~0', '~')
        value = value[int(key)] if isinstance(value, list) else value[key]
    return value


def dictionaries(value):
    if isinstance(value, dict):
        yield value
        for child in value.values():
            yield from dictionaries(child)
    elif isinstance(value, list):
        for child in value:
            yield from dictionaries(child)


class TemplateReuseTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.protocol = Protocol(str(BASE.parent / 'protocol'))
        cls.payloads = {p.relative_to(BASE).as_posix(): json.loads(p.read_text(encoding="utf-8"))
                        for p in BASE.rglob('a2ui.json')}

    def test_windows_inventory_supports_portable_payload_lookup(self):
        projected = [Mock(relative_to=Mock(return_value=PureWindowsPath(name)),
                          read_text=Mock(return_value=json.dumps(messages)))
                     for name, messages in self.payloads.items()]
        class ProjectedReuseTest(TemplateReuseTest):
            pass
        with patch.object(Path, 'rglob', return_value=projected):
            ProjectedReuseTest.setUpClass()
        self.assertEqual(self.payloads, ProjectedReuseTest.payloads)
        ProjectedReuseTest().test_active_media_ledger_has_no_unused_entries()

    def check(self, messages):
        self.assertEqual([], lint(messages, self.protocol)[0])
        self.assertTrue(preflight(messages, self.protocol, mode='new-card')['valid'])
        data = next(m['updateDataModel']['value'] for m in messages if 'updateDataModel' in m)
        components = component_definitions(messages)
        for value in dictionaries(components):
            if set(value) == {'path'} and value['path'].startswith('/'):
                get(data, value['path'])
        return data, components

    def test_every_complete_payload_initializes_all_absolute_bindings(self):
        for name, messages in self.payloads.items():
            with self.subTest(payload=name):
                self.check(messages)

    def test_separate_component_and_data_orders_preserve_template_contracts(self):
        for name, source in self.payloads.items():
            creation = copy.deepcopy(source[0])
            components = creation['createSurface'].pop('components')
            component_message = {'version': creation['version'], 'updateComponents': {
                'surfaceId': creation['createSurface']['surfaceId'], 'components': components}}
            data_message = copy.deepcopy(source[1])
            expected = self.check(source)
            for updates in [(component_message, data_message), (data_message, component_message)]:
                with self.subTest(payload=name, first=next(k for k in updates[0] if k != 'version')):
                    self.assertEqual(expected, self.check([creation, *updates]))

    def test_public_inventory_does_not_require_split_packages_or_assembler(self):
        self.assertFalse(list(BASE.rglob('layout.json')))
        self.assertFalse(list(BASE.rglob('data.schema.json')))
        self.assertFalse(list(BASE.rglob('manifest.json')))
        self.assertFalse((ROOT / 'skills/dingtalk-aicard/scripts/a2ui_business_template.py').exists())
        self.assertFalse((BASE / 'catalog.json').exists())

    def test_direct_reuse_allocates_distinct_surfaces_without_changing_bindings(self):
        for name, source in self.payloads.items():
            frozen = copy.deepcopy(source)
            outputs = []
            for identity in ['demo-independent-one', 'demo-independent-two']:
                messages = copy.deepcopy(source)
                for message in messages:
                    next(v for k, v in message.items() if k != 'version')['surfaceId'] = identity
                self.check(messages)
                outputs.append(messages)
            self.assertEqual(source, frozen)
            self.assertNotEqual(outputs[0][0], outputs[1][0])
            self.assertEqual(component_definitions(outputs[0]), component_definitions(outputs[1]))

    def test_derivation_can_add_and_remove_a_bound_component(self):
        for name, source in self.payloads.items():
            messages = copy.deepcopy(source)
            data, components = self.check(messages)
            root = next(c for c in components if c['id'] == 'root')
            # Preserve a non-Column root by introducing a new parent, not dropping it.
            for c in components:
                if c['id'] == 'root': c['id'] = 'derived-original-root'
            data['derived'] = {'note': 'Synthetic derived content'}
            components.extend([{'id': 'derived-note', 'component': 'Text', 'text': {'path': '/derived/note'}},
                               {'id': 'root', 'component': 'Column', 'children': ['derived-original-root', 'derived-note']}])
            self.check(messages)
            next(c for c in components if c['id'] == 'root')['children'] = ['derived-original-root']
            components[:] = [c for c in components if c['id'] != 'derived-note']
            del data['derived']
            self.check(messages)

    def test_fictional_content_excludes_source_business_identities_and_portraits(self):
        # Localized denied literals detect private/reference copy, not protocol or CDN branding.
        patterns = ['阿里', 'Alibaba', 'alibaba', 'Qwen', 'qwen', '千问', '通义', '钉钉', '小钉', '钉三多']
        denied = re.compile('|'.join(patterns))
        assets = json.loads((MEDIA / 'https-media.json').read_text(encoding="utf-8"))['assets']
        assets += json.loads((MEDIA / 'provenance.json').read_text(encoding="utf-8"))['nativeMarkdownFileArtwork']['assets']
        infrastructure = {a['url'] for a in assets} | {'https://dingtalk.com/card/a2ui/catalogs/public/catalog.json'}
        for name, messages in self.payloads.items():
            for obj in dictionaries(messages):
                for key, value in obj.items():
                    if isinstance(value, str):
                        if value.startswith(('https://', 'http://')) and value not in infrastructure:
                            self.assertIn(urlsplit(value).hostname, {'example.com', 'example.org', 'example.net'}, (name, key, 'Unapproved mock destination'))
                        if value not in infrastructure:
                            self.assertIsNone(denied.search(value), (name, key, value))
                    if key in ['url', 'darkUrl'] and isinstance(value, str):
                        self.assertNotRegex(value, r'meeting-avatar')

    def test_active_media_ledger_has_no_unused_entries(self):
        urls = set()
        for messages in self.payloads.values():
            for obj in dictionaries(messages):
                for value in obj.values():
                    if isinstance(value, str) and value.startswith('https://'):
                        urls.add(value)
        assets = json.loads((MEDIA / 'https-media.json').read_text(encoding="utf-8"))['assets']
        self.assertTrue(assets)
        for asset in assets:
            self.assertIn(asset['url'], urls)
            self.assertTrue(asset['references'])
        self.assertEqual(len(assets), len({a['url'] for a in assets}),
                         'Deduplicate shared media without freezing asset choices.')

    def test_broken_binding_and_missing_component_are_detected(self):
        messages = copy.deepcopy(next(iter(self.payloads.values())))
        components = component_definitions(messages)
        components.append({'id': 'broken', 'component': 'Text', 'text': {'path': '/missing/value'}})
        with self.assertRaises(KeyError): self.check(messages)
        messages = copy.deepcopy(next(iter(self.payloads.values())))
        root = next(c for c in component_definitions(messages) if c['id'] == 'root')
        root['children'] = ['not-defined']
        self.assertFalse(preflight(messages, self.protocol, mode='new-card')['valid'])

    def test_narrow_data_updates_preserve_template_components(self):
        for name, source in self.payloads.items():
            creation = copy.deepcopy(source)
            model, components = self.check(creation)
            fields = [c['text']['path'] for c in components
                         if c['component'] == 'Text' and isinstance(c.get('text'), dict)
                         and c['text'].get('path', '').startswith('/')
                         and isinstance(get(model, c['text']['path']), str)]
            if not fields:
                continue
            field = fields[0]
            delta = [{'version': 'v1.0', 'updateDataModel': {
                'surfaceId': creation[0]['createSurface']['surfaceId'],
                'path': field, 'value': 'Updated example'}}]
            with self.subTest(payload=name):
                self.assertEqual([], lint(delta, self.protocol)[0])
                keys = [part.replace('~1', '/').replace('~0', '~') for part in field.split('/')[1:]]
                parent = model
                for key in keys[:-1]:
                    parent = parent[int(key)] if isinstance(parent, list) else parent[key]
                key = int(keys[-1]) if isinstance(parent, list) else keys[-1]
                parent[key] = delta[0]['updateDataModel']['value']
                self.check(creation)
                self.assertEqual('Updated example', get(model, field))
                self.assertEqual(component_definitions(source), component_definitions(creation))

    def test_public_scene_directories_contain_only_the_payload(self):
        for payload in BASE.glob('*/a2ui.json'):
            self.assertEqual([payload], sorted(payload.parent.iterdir()))



if __name__ == '__main__': unittest.main()
