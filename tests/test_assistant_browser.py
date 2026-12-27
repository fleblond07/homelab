import unittest
from pathlib import Path

import yaml

ROLE = Path(__file__).resolve().parents[1] / 'roles/assistant_browser'


class BrowserTest(unittest.TestCase):
    def test_isolation(self):
        path = ROLE / 'files/compose.yaml'
        self.assertTrue(path.exists())
        service = yaml.safe_load(path.read_text())['services']['browser']
        self.assertNotIn('ports', service)
        self.assertNotIn('network_mode', service)
        self.assertEqual(service['user'], '1000:1000')
        self.assertEqual(service['volumes'], ['./profile:/home/pwuser/.local/share/ao'])
        self.assertEqual(service['cap_drop'], ['ALL'])
        defaults = yaml.safe_load((ROLE / 'defaults/main.yml').read_text())
        self.assertIs(defaults['assistant_browser_enabled'], False)
