import unittest
from pathlib import Path
import yaml


class Voice(unittest.TestCase):
    def test_isolated_service(self):
        role = Path(__file__).resolve().parents[1] / 'roles/hermes_voice'
        self.assertIs(yaml.safe_load((role / 'defaults/main.yml').read_text())['hermes_voice_enabled'], False)
        service = yaml.safe_load((role / 'files/compose.yaml').read_text())['services']['speech']
        self.assertEqual(service['network_mode'], 'none')
        self.assertNotIn('ports', service)
        self.assertTrue(service['read_only'])
        self.assertEqual(service['cap_drop'], ['ALL'])
        self.assertIn('no-new-privileges:true', service['security_opt'])
        self.assertEqual(service['volumes'], ['./socket:/run/voice'])
