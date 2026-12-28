import json
import unittest
from pathlib import Path

import yaml

ROLE = Path(__file__).resolve().parents[1] / 'roles/assistant_browser'


class BrowserTest(unittest.TestCase):
    def test_browser_seccomp(self):
        files = ROLE / 'files'
        browser = yaml.safe_load((files / 'compose.yaml').read_text())['services']['browser']
        self.assertEqual(browser['security_opt'], [
            'no-new-privileges:true', 'seccomp=/opt/assistant-browser/seccomp.json'])
        self.assertNotIn('cap_add', browser)
        policy = json.loads((files / 'seccomp.json').read_text())
        self.assertEqual(policy['defaultAction'], 'SCMP_ACT_ERRNO')
        allowed = {name for rule in policy['syscalls'] if rule['action'] == 'SCMP_ACT_ALLOW'
                   and not any(rule.get(k) for k in ('includes', 'excludes', 'args'))
                   for name in rule['names']}
        self.assertTrue({'clone', 'setns', 'unshare', 'chroot'} <= allowed)
        self.assertFalse({'mount', 'bpf', 'ptrace'} & allowed)

    def test_isolation(self):
        path = ROLE / 'files/compose.yaml'
        self.assertTrue(path.exists())
        service = yaml.safe_load(path.read_text())['services']['browser']
        self.assertNotIn('ports', service)
        self.assertNotIn('network_mode', service)
        self.assertEqual(service['user'], '1000:1000')
        self.assertEqual(service['volumes'], ['./profile:/home/pwuser/.local/share/ao', './secrets:/run/ao:ro'])
        self.assertNotIn('command', service)
        self.assertEqual(service['cap_drop'], ['ALL'])
        defaults = yaml.safe_load((ROLE / 'defaults/main.yml').read_text())
        self.assertIs(defaults['assistant_browser_enabled'], False)

    def test_readiness_and_build_policy(self):
        service = yaml.safe_load((ROLE / 'files/compose.yaml').read_text())['services']['browser']
        self.assertIn('healthcheck', service)
        self.assertEqual(service['healthcheck']['test'], ['CMD', 'python', '-m', 'ao', 'health'])
        tasks = (ROLE / 'tasks/main.yml').read_text()
        self.assertNotIn('up --build', tasks)
        self.assertNotIn('.stderr', tasks)
        self.assertIn('--wait-timeout', tasks)
        runtime = yaml.safe_load(tasks)[0]['block'][-1]
        self.assertEqual(runtime['when'], 'not ansible_check_mode')
        commands = [t.get('ansible.builtin.command', {}) for t in runtime['block']]
        start = next(i for i, cmd in enumerate(commands) if 'docker compose up' in str(cmd))
        self.assertIsInstance(commands[start + 1], dict)
        self.assertEqual(commands[start + 1].get('argv'),
                         ['docker', 'exec', 'assistant-browser', 'timeout', '15s', 'python', '-m', 'ao', 'health'])
        self.assertIn('checksum', tasks)
        self.assertNotIn('coursesu.py', tasks)
        block = yaml.safe_load(tasks)[0]['block']
        secret = next(t for t in block if t.get('ansible.builtin.copy', {}).get('dest', '').endswith('/providers.json'))
        self.assertTrue(secret['no_log'])
        self.assertFalse(secret['diff'])
        self.assertEqual(secret['ansible.builtin.copy']['mode'], '0400')

    def test_reader_opt_in(self):
        defaults = yaml.safe_load((ROLE / 'defaults/main.yml').read_text())
        self.assertFalse(defaults['assistant_browser_cart_reader_enabled'])
        reader = yaml.safe_load((ROLE / 'files/reader.yaml').read_text())['services']['browser']
        self.assertEqual(reader['command'], ['python', '-m', 'ao.reader'])
        self.assertEqual(reader['volumes'], ['./reader:/run/cart-reader'])

    def test_gateway_opt_in(self):
        hermes = ROLE.parent / 'hermes'
        self.assertFalse(yaml.safe_load((hermes / 'defaults/main.yml').read_text())['hermes_cart_reader_enabled'])
        template = (hermes / 'templates/compose.yml.j2').read_text()
        self.assertIn('if hermes_cart_reader_enabled', template)
        self.assertIn('/opt/assistant-browser/reader:/run/cart-reader:ro', template)
        self.assertNotIn('/opt/assistant-browser/secrets', template)
        self.assertNotIn('docker.sock', template)
