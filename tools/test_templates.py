#!/usr/bin/env python3
"""Check the distributed template contracts without claiming client acceptance."""
import hashlib
import copy
import json
from pathlib import Path, PureWindowsPath
from unittest.mock import Mock, patch
from types import SimpleNamespace
import re
import sys
import unittest

ROOT = Path(__file__).resolve().parent.parent
BASE = ROOT / 'skills/dingtalk-aicard/references/templates'
MEDIA = ROOT / 'dev/template-assets'
sys.path.insert(0, str(ROOT / 'skills/dingtalk-aicard/scripts'))
from aicard_lint import Protocol, lint, preflight
from template_resources import validate_media, component_definitions, format_reuse_boundary, template_reuse_facts

# Chinese literals are intentional localized synthetic examples.


class TemplateTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.protocol = Protocol(str(BASE.parent / 'protocol'))
        cls.templates = {p.parent.name: (p, json.loads(p.read_text(encoding="utf-8")))
                       for p in sorted(BASE.glob('*/a2ui.json'))}
        cls.payloads = {p.parent.name: json.loads(p.read_text(encoding="utf-8")) for p in BASE.rglob('a2ui.json')}

    def test_windows_inventory_keys_resolve_media_references(self):
        projected = []
        for path, messages in self.templates.values():
            windows_path = PureWindowsPath('C:/templates') / path.relative_to(BASE).as_posix()
            projected.append(SimpleNamespace(
                parent=windows_path.parent,
                relative_to=Mock(return_value=windows_path.relative_to('C:/templates')),
                read_text=Mock(return_value=json.dumps(messages))))
        class ProjectedTemplateTest(TemplateTest):
            pass
        with patch.object(Path, 'rglob', return_value=projected):
            ProjectedTemplateTest.setUpClass()
        self.assertEqual(self.payloads, ProjectedTemplateTest.payloads)
        manifest = json.loads((MEDIA / 'https-media.json').read_text(encoding='utf-8'))
        provenance = json.loads((MEDIA / 'provenance.json').read_text(encoding='utf-8'))
        self.assertEqual([], validate_media(ProjectedTemplateTest.payloads, manifest, provenance))

    def test_selected_reference_inventory_without_development_media(self):
        self.assertTrue(self.templates)
        self.assertEqual(len(self.templates), len(self.payloads))
        for path in BASE.rglob('*'):
            self.assertNotIn(path.suffix.lower(), {'.png', '.svg', '.jpg', '.jpeg', '.gif', '.webp'})

    def test_interview_stages_bind_model_copy_and_submit_current_form(self):
        messages = self.payloads['interview-feedback']
        components = {c['id']: c for c in component_definitions(messages)}
        data = messages[1]['updateDataModel']['value']
        self.assertEqual(data['interview']['recommendedLevel'], data['form']['level'])
        for stage, intro, field, button, event in [
                (1, 'review-intro', 'reviewMarkdown', 'review-confirm', 'interview_review_confirm'),
                (2, 'recommendation-intro', 'recommendationMarkdown', 'submit', 'interview_feedback_submit')]:
            self.assertEqual('Markdown', components[intro]['component'])
            self.assertEqual({'path': '/interview/' + field}, components[intro]['content'])
            self.assertTrue(data['interview'][field])
            action = components[button]['action']['event']
            self.assertEqual(event, action['name'])
            self.assertEqual({'identity': {'path': '/identity'}, 'form': {'path': '/form'},
                              'step': {'path': '/view/step'}}, action['context'])
            layout = components['review' if stage == 1 else 'recommendation']
            self.assertEqual({'call': 'eq', 'args': {'a': {'path': '/view/step'}, 'b': stage}}, layout['visible'])

    def test_interview_invalid_stage_has_no_submission_action(self):
        components = {c['id']: c for c in component_definitions(self.payloads['interview-feedback'])}
        fallback = components['invalid-step']
        self.assertIn('invalid-step', components['root']['children'])
        self.assertNotIn('action', fallback)
        self.assertEqual({'call': 'not', 'args': {'value': {'call': 'or', 'args': {
            'values': [components['review']['visible'], components['recommendation']['visible']]}}}},
            fallback['visible'])

    def test_company_changed_heading_sizes_use_documented_tokens(self):
        components = component_definitions(self.payloads['company-investigation'])
        changed = [c['sizeToken'] for c in components if c.get('sizeToken') in {
            'common_h2_text_style__font_size', 'common_h4_text_style__font_size'}]
        self.assertEqual(9, len(changed))
        self.assertFalse(any('_bold_text_style__font_size' in c.get('sizeToken', '') for c in components))

    def test_invitation_starts_empty_and_submits_validated_form(self):
        messages = self.payloads['meeting-invitation']
        components = {c['id']: c for c in component_definitions(messages)}
        self.assertEqual([], messages[1]['updateDataModel']['value']['form']['attendees'])
        self.assertEqual('UserPicker', components['attendees']['component'])
        self.assertEqual({'path': '/form/attendees'}, components['attendees']['value'])
        button = components['generate']
        self.assertEqual({'event': {'name': 'meeting_invitation_submit', 'context': {
            'requestId': {'path': '/meeting/requestId'}, 'form': {'path': '/form'}}}}, button['action'])
        self.assertEqual(3, len(button['checks']))
        checked_paths = set(re.findall(r'"path": "([^"]+)"', json.dumps(button['checks'])))
        self.assertEqual({'/form/topic', '/form/attendees', '/form/customTopic'}, checked_paths)

    def test_complete_payloads_pass_protocol_and_preflight(self):
        for slug, (_, messages) in self.templates.items():
            with self.subTest(slug=slug):
                diagnostics, _ = lint(messages, self.protocol)
                self.assertEqual([], diagnostics)
                self.assertTrue(preflight(messages, self.protocol)['valid'])
                self.assertEqual(['createSurface', 'updateDataModel'],
                                 [next(k for k in m if k != 'version') for m in messages])
                ids = {next(v for k, v in m.items() if k != 'version')['surfaceId'] for m in messages}
                self.assertEqual(1, len(ids))

    def test_shared_index_routes_to_every_template_without_duplicate_guides(self):
        index = BASE / 'README.md'
        targets = re.findall(r'\]\(([^)]+)\)', index.read_text(encoding="utf-8"))
        linked = {(BASE / target).resolve() for target in targets if target.endswith('/a2ui.json')}
        self.assertEqual({p.resolve() for p, _ in self.templates.values()}, linked)
        for target in targets:
            self.assertTrue((BASE / target.split('#')[0]).resolve().is_file(), target)
        for path, _ in self.templates.values():
            self.assertFalse((path.parent / 'README.md').exists())
        self.assertFalse((BASE / 'catalog.json').exists())

    def test_index_reuse_boundaries_match_bindings_and_application_events(self):
        rows = [line for line in (BASE / 'README.md').read_text(encoding='utf-8').splitlines()
                if re.search(r'\]\([^)]*/a2ui\.json\)', line)]
        self.assertEqual(len(self.templates), len(rows))
        for row in rows:
            slug = re.search(r'\]\(([^/)]+)/a2ui\.json\)', row).group(1)
            boundary = row.split('|')[4].strip()
            fields = dict(field.strip().split(': ', 1) for field in boundary.split('; '))
            documented = {
                'fixed': {path: int(count) for path, count in re.findall(r'`([^`]+)`=(\d+)', fields['Fixed'])},
                **{key: re.findall(r'`([^`]+)`', fields[label]) for key, label in (
                    ('repeated', 'Repeated'), ('events', 'Events'), ('input_events', 'Input events'))},
            }
            facts = template_reuse_facts(self.templates[slug][1])
            hint = f'run python3 tools/template_resources.py {self.templates[slug][0].relative_to(ROOT)}'
            with self.subTest(template=slug):
                self.assertEqual(facts, documented, hint)
                self.assertEqual(format_reuse_boundary(facts), boundary, hint)

    def test_repeated_columns_and_fixed_array_slots_are_distinct(self):
        fixture = [{'createSurface': {'components': [
            {'id': 'leaders', 'component': 'Column',
             'children': {'componentId': 'leader-row', 'path': '/leaders'}},
            {'id': 'leader-row', 'component': 'Text', 'text': {'path': 'name'}},
            {'id': 'recommendation', 'component': 'Text', 'text': {'path': '/recommended/0/title'}},
        ], 'dataModel': {'leaders': [{'name': 'Example'}],
                         'recommended': [{'title': 'Visible'}, {'title': 'Not referenced'}]}}}]
        facts = template_reuse_facts(fixture)
        self.assertEqual(['/leaders'], facts['repeated'])
        self.assertEqual({'/recommended': 1}, facts['fixed'])

    def test_input_events_include_previously_omitted_controls_and_parent_context(self):
        for kind in ('Slider', 'CheckboxListMulti', 'CheckableImageList', 'ConversationPicker'):
            fixture = [{'createSurface': {'dataModel': {'form': {'selection': []}}, 'components': [
                {'id': 'input', 'component': kind, 'value': {'path': '/form/selection'}},
                {'id': 'submit', 'component': 'Button', 'action': {
                    'event': {'name': 'submit', 'context': {'form': {'path': '/form'}}}}},
            ]}}]
            with self.subTest(component=kind):
                self.assertEqual(['submit'], template_reuse_facts(fixture)['input_events'])
                fixture[0]['createSurface']['components'][1]['action']['event']['context'] = {
                    'other': {'path': '/unrelated'}}
                self.assertEqual([], template_reuse_facts(fixture)['input_events'])

    def test_input_event_classification_follows_the_input_catalog(self):
        fixture = [{'createSurface': {'components': [
            {'id': 'input', 'component': 'FutureInput', 'value': {'path': '/form/value'}},
            {'id': 'submit', 'component': 'ButtonGroup', 'buttons': [{'action': {
                'event': {'name': 'submit', 'context': {'value': {'path': '/form/value'}}}}}]},
        ]}}]
        catalog = {'FutureInput': {'properties': {'value': {}}}}
        self.assertEqual(['submit'], template_reuse_facts(fixture, catalog)['input_events'])
        fixture[0]['createSurface']['components'][0]['disabled'] = True
        self.assertEqual([], template_reuse_facts(fixture, catalog)['input_events'])

    def test_template_images_exclude_inline_data_for_pc_delivery(self):
        manifest = json.loads((MEDIA / 'https-media.json').read_text(encoding="utf-8"))
        provenance = json.loads((MEDIA / 'provenance.json').read_text(encoding="utf-8"))
        self.assertTrue(manifest['assets'])
        self.assertEqual([], validate_media(
            self.payloads, manifest, provenance))
        for slug, (_, messages) in self.templates.items():
            with self.subTest(slug=slug):
                self.assertNotIn('data:image/', json.dumps(messages))

    def test_media_verification_rejects_changed_literal_and_bound_urls(self):
        payloads = self.payloads
        manifest = json.loads((MEDIA / 'https-media.json').read_text(encoding="utf-8"))
        provenance = json.loads((MEDIA / 'provenance.json').read_text(encoding="utf-8"))
        for slug, bound in [('company-investigation', False)]:
            changed = copy.deepcopy(payloads)
            if bound:
                changed[slug][1]['updateDataModel']['value']['media']['avatar'] = 'http://invalid.example/avatar.png'
            else:
                next(c for c in component_definitions(changed[slug])
                     if c['id'] == 'attachment-file-icon')['url'] = 'https://invalid.example/icon.png'
            with self.subTest(template=slug):
                self.assertTrue(any(e['code'] == 'unverified_image_url'
                                    for e in validate_media(changed, manifest, provenance)))

    def test_media_verification_rejects_stale_manifest_pointers(self):
        manifest = json.loads((MEDIA / 'https-media.json').read_text(encoding="utf-8"))
        asset = next(asset for asset in manifest['assets'] if asset['references'])
        asset['references'][0]['path'] = '/0/createSurface/components/0/id'
        errors = validate_media(self.payloads,
                                manifest, json.loads((MEDIA / 'provenance.json').read_text(encoding="utf-8")))
        self.assertTrue(any(e['code'] == 'asset_reference_error' for e in errors))

    def test_application_events_identify_existing_model_targets(self):
        from template_resources import pointer_value
        for slug, (_, messages) in self.templates.items():
            data = next(m['updateDataModel']['value'] for m in messages if 'updateDataModel' in m)
            components = {c['id']: c for c in component_definitions(messages)}

            def visit(component_id, scope):
                component = components[component_id]
                event = component.get('action', {}).get('event')
                if event:
                    with self.subTest(template=slug, component=component_id, event=event['name']):
                        self.assertTrue(event['name'])
                        self.assertTrue(event['context'])
                        for value in event['context'].values():
                            if isinstance(value, dict) and 'path' in value:
                                path = value['path']
                                model = data if path.startswith('/') else scope
                                self.assertIsNotNone(pointer_value(model, '/' + path.lstrip('/')))
                children = component.get('children', [])
                if isinstance(children, dict):
                    path = children['path']
                    model = data if path.startswith('/') else scope
                    for item in pointer_value(model, '/' + path.lstrip('/')):
                        visit(children['componentId'], item)
                else:
                    for child in children:
                        visit(child, scope)
                if 'child' in component:
                    visit(component['child'], scope)
                for tab in component.get('tabs', []):
                    visit(tab['child'], scope)

            visit('root', data)

    def test_discovery_has_one_complete_payload_per_scene(self):
        self.assertEqual({path.resolve() for path, _ in self.templates.values()},
                         {path.resolve() for path in BASE.rglob('a2ui.json')})

    def test_attachment_uses_native_markdown_artwork_and_themed_actions(self):
        components = {c['id']: c for c in component_definitions(self.templates['company-investigation'][1])}
        file_icon = components['attachment-file-icon']
        self.assertEqual('Image', file_icon['component'])
        self.assertIn('markdown_light.', file_icon['url'])
        self.assertIn('markdown_dark.', file_icon['darkUrl'])
        self.assertFalse(file_icon['previewEnabled'])
        for ident in ['attachment-preview-icon', 'attachment-download-icon']:
            node = components[ident]
            self.assertIn(node['component'], ['Text', 'Icon'])
            self.assertNotIn('url', node)
            self.assertIn('colorToken', node)
        self.assertEqual('#00000000', components['attachment-card']['backgroundColor'])
        self.assertNotIn('backgroundColorToken', components['attachment-card'])

    def test_company_example_is_fictional_and_totals_are_coherent(self):
        data = self.templates['company-investigation'][1][1]['updateDataModel']['value']['report']
        self.assertIn('15,000', data['transactionsTitle'])
        self.assertEqual(['4,000', '5,000', '6,000'], [row['amount'] for row in data['table']['data']])
        self.assertEqual('低风险', data['risk'])
        self.assertIn('虚构', data['summary'])


if __name__ == '__main__':
    unittest.main()
