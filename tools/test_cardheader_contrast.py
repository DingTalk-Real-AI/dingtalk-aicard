"""Every packaged contrast check flags CardHeader titles and panel-held CollapsiblePanel titles below 4.5:1."""
import json
from pathlib import Path
import tempfile
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ['skills/dingtalk-aicard', 'skills/dingtalk-aicard-builder']


class CardHeaderContrastTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.work = Path(directory.name)

    def run_check(self, package, components):
        card = self.work / 'card.a2ui.json'
        card.write_text(json.dumps([{'version': 'v1.0', 'createSurface': {
            'surfaceId': 's', 'catalogId': 'https://a2ui.dingtalk.com/catalog/v1.0', 'components': components}}]))
        result = subprocess.run([sys.executable, '-I', str(ROOT / package / 'scripts/aicard_contrast.py'), str(card),
                                 '--format', 'json'], capture_output=True, text=True, timeout=30)
        return json.loads(result.stdout)

    def findings(self, package, theme):
        header = {'id': 'h', 'component': 'CardHeader', 'title': 'Weekly report'}
        if theme is not None:
            header['theme'] = theme
        report = self.run_check(package, [{'id': 'root', 'component': 'Column', 'children': ['h', 't']}, header,
                                          {'id': 't', 'component': 'Text', 'text': 'Body'}])
        return {f['id']: f['contrast'] for f in report['findings']}

    def test_colored_themes_are_flagged_with_measured_ratios(self):
        for package in SCRIPTS:
            with self.subTest(package=package):
                self.assertEqual(self.findings(package, 'orange'), {'h': 2.06})
                self.assertEqual(self.findings(package, 'yellow'), {'h': 1.51})
                self.assertEqual(self.findings(package, '#00b853'), {'h': 2.26})

    def test_default_blue_is_flagged_and_a_bound_theme_is_unmeasured(self):
        for package in SCRIPTS:
            with self.subTest(package=package):
                for theme in (None, 'blue', '#0066FF', 'unknown'):
                    self.assertEqual(self.findings(package, theme), {'h': 4.45})
                report = self.run_check(package, [{'id': 'h', 'component': 'CardHeader',
                                                   'title': 'Report', 'theme': {'path': '/theme'}}])
                self.assertEqual(report['findings'], [])
                self.assertEqual([(item['id'], item['property']) for item in report['unmeasured']], [('h', 'theme')])

    def test_collapsible_title_is_flagged_only_on_a_filled_panel(self):
        def card(panel):
            box = {'id': 'box', 'component': 'Card', 'child': 'c'}
            if panel:
                box['backgroundColorToken'] = panel
            return [{'id': 'root', 'component': 'Column', 'children': ['box']}, box,
                    {'id': 'c', 'component': 'CollapsiblePanel', 'title': 'Steps', 'children': ['t']},
                    {'id': 't', 'component': 'Text', 'text': 'Body'}]
        for package in SCRIPTS:
            with self.subTest(package=package):
                self.assertEqual(self.run_check(package, card(None))['findings'], [])
                self.assertEqual(self.run_check(package, card('extended_blue0_color'))['findings'][0]['contrast'], 4.36)
                self.assertEqual(self.run_check(package, card('common_bg_color'))['findings'][0]['contrast'], 4.42)


if __name__ == '__main__':
    unittest.main()
