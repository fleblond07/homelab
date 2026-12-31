import ipaddress
import json
import subprocess
import tempfile
import unittest
from pathlib import Path

import yaml

from roles.hermes.files.gaming_peer import reconcile


ROOT = Path(__file__).resolve().parents[1]
SETTINGS = {
    "hermes_enabled": True,
    "hermes_model_endpoint": "192.0.2.10:8080",
    "hermes_model_api_key": "LAN-SECRET",
    "hermes_model_certificate": "CERTIFICATE",
    "hermes_openrouter_api_key": "CLOUD-SECRET",
    "hermes_public_url": "https://hermes.example.ts.net",
    "hermes_tailscale_auth_key": "tskey-$ECRET",
}


def render(**settings):
    with tempfile.TemporaryDirectory() as directory:
        output = Path(directory)
        play = {
            "hosts": "localhost",
            "connection": "local",
            "gather_facts": False,
            "vars_files": [str(ROOT / f"roles/{role}/defaults/main.yml") for role in ("homelab_networks", "hermes")],
            "tasks": [
                {
                    "ansible.builtin.template": {
                        "src": str(ROOT / "roles/homelab_networks/templates/container-firewall.sh.j2"),
                        "dest": str(output / "firewall"),
                    }
                },
                {
                    "ansible.builtin.template": {
                        "src": str(ROOT / "roles/hermes/templates/compose.yml.j2"),
                        "dest": str(output / "compose"),
                    }
                },
                {
                    "ansible.builtin.copy": {
                        "content": "{{ {'managed': hermes_managed_config, 'serve': hermes_serve_config, 'env': hermes_managed_env} | to_json }}",
                        "dest": str(output / "config"),
                    }
                },
            ],
        }
        playbook = output / "render.yml"
        playbook.write_text(yaml.safe_dump([play]))
        result = subprocess.run(
            ["ansible-playbook", "-i", "localhost,", "-e", json.dumps(settings), str(playbook)],
            capture_output=True,
            text=True,
        )
        if result.returncode:
            raise AssertionError(result.stdout + result.stderr)
        config = json.loads((output / "config").read_text())
        compose = yaml.safe_load((output / "compose").read_text())
        return compose, config, (output / "firewall").read_text()


class Hermes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.compose, config, cls.firewall = render(**SETTINGS)
        cls.managed, cls.serve, cls.env = config["managed"], config["serve"], config["env"]

    def test_nothing_is_reachable_without_the_tailnet(self):
        for service in self.compose["services"].values():
            self.assertNotIn("ports", service)
            self.assertNotIn("network_mode", service)
            self.assertNotIn("docker.sock", str(service))
        self.assertNotIn("AllowFunnel", self.serve)

    def test_private_route_and_trusted_proxy_match_the_container_addresses(self):
        address = {name: service["networks"]["hermes"]["ipv4_address"] for name, service in self.compose["services"].items()}
        handler = self.serve["Web"]["${TS_CERT_DOMAIN}:443"]["Handlers"]["/"]
        self.assertEqual(handler, {"Proxy": f"http://{address['hermes']}:9120"})
        self.assertEqual(self.managed["dashboard"]["trusted_proxies"], [address["tailscale"]])

    def test_containers_run_with_reduced_privileges(self):
        for service in self.compose["services"].values():
            self.assertEqual(service["cap_drop"], ["ALL"])
            self.assertEqual(service["security_opt"], ["no-new-privileges:true"])
            self.assertNotIn("privileged", service)
            self.assertIn("@sha256:", service["image"])

    def test_local_model_is_primary_with_its_own_certificate_and_key(self):
        self.assertEqual(self.managed["model"], {"provider": "private-model", "default": "qwen4-35b-a3b"})
        provider = self.managed["providers"]["private-model"]
        self.assertEqual(provider["base_url"], "https://192.0.2.10:8080/v1")
        self.assertEqual(provider["ssl_ca_cert"], "/etc/hermes/private-model.crt")
        self.assertNotIn("ssl_verify", provider)
        self.assertEqual(
            provider["models"]["qwen4-35b-a3b"],
            {"context_length": 65536, "reasoning_efforts": ["low", "high", "xhigh"]},
        )
        self.assertEqual(self.env[provider["key_env"]], "LAN-SECRET")

    def test_openrouter_is_the_only_fallback_and_may_not_keep_data(self):
        (fallback,) = self.managed["fallback_providers"]
        self.assertEqual((fallback["provider"], fallback["model"]), ("openrouter", "z-ai/glm-5.3-flash"))
        self.assertEqual(self.env[fallback["key_env"]], "CLOUD-SECRET")
        self.assertEqual(self.managed["provider_routing"]["data_collection"], "deny")

    def test_compression_follows_the_configured_fallback_without_reasoning(self):
        _, config, _ = render(**SETTINGS, hermes_fallback_model="example/override")
        managed = config["managed"]
        compression = managed["auxiliary"]["compression"]
        self.assertEqual(compression["provider"], "openrouter")
        self.assertEqual(compression["model"], "example/override")
        self.assertEqual(managed["fallback_providers"][0]["model"], compression["model"])
        self.assertEqual(compression["reasoning_effort"], "none")
        self.assertEqual(managed["compression"], {"enabled": True, "threshold": 0.65, "target_ratio": 0.20})

    def test_unavailable_model_is_detected_without_repeated_attempts(self):
        self.assertEqual(self.managed["agent"]["api_max_retries"], 1)
        hermes = self.compose["services"]["hermes"]
        self.assertEqual(hermes["environment"]["HERMES_STREAM_RETRIES"], "0")
        self.assertEqual(hermes["sysctls"], {"net.ipv4.tcp_syn_retries": 2})

    def test_only_supported_reasoning_levels_are_requested(self):
        self.assertEqual(self.managed["agent"]["reasoning_effort"], "low")
        self.assertEqual(self.managed["auxiliary"]["title_generation"]["reasoning_effort"], "low")

    def test_secrets_stay_out_of_settings_and_compose(self):
        for rendered in (self.managed, self.compose):
            self.assertNotIn("LAN-SECRET", str(rendered))
            self.assertNotIn("CLOUD-SECRET", str(rendered))

    def test_risky_commands_need_approval_and_settings_are_read_only(self):
        self.assertEqual(self.managed["approvals"], {"mode": "manual", "cron_mode": "deny", "unattended_mode": "deny"})
        self.assertIn("/srv/homelab/config/hermes/managed:/etc/hermes:ro", self.compose["services"]["hermes"]["volumes"])

    def test_network_range_is_never_assigned_automatically_by_docker(self):
        defaults = yaml.safe_load((ROOT / "roles/homelab_networks/defaults/main.yml").read_text())
        subnet = ipaddress.ip_network(defaults["homelab_networks_hermes_subnet"])
        for pool in ("172.16.0.0/12", "192.168.0.0/16"):
            self.assertFalse(subnet.overlaps(ipaddress.ip_network(pool)))
        for name in ("homelab_networks_hermes_address", "homelab_networks_hermes_proxy_address"):
            self.assertIn(ipaddress.ip_address(defaults[name]), subnet)

    def test_auth_key_is_escaped_for_compose(self):
        self.assertEqual(self.compose["services"]["tailscale"]["environment"]["TS_AUTHKEY"], "tskey-$$ECRET")
        self.assertNotIn("ECRET", str(self.compose["services"]["hermes"]))

    def test_changed_settings_key_or_certificate_recreate_hermes(self):
        label = "homelab.config-hash"
        hashes = {self.compose["services"]["hermes"]["labels"][label]}
        for name in ("hermes_model_name", "hermes_model_api_key", "hermes_model_certificate"):
            compose, *_ = render(**SETTINGS | {name: "changed"})
            hashes.add(compose["services"]["hermes"]["labels"][label])
        self.assertEqual(len(hashes), 4)

    def test_remote_machine_only_opens_web_access_by_default(self):
        machine = {"hostname": "gaming.example.ts.net", "ip": "100.64.1.2"}
        compose, config, firewall = render(**SETTINGS, hermes_remote_machine=machine)
        self.assertEqual(compose["services"]["hermes"]["extra_hosts"], {machine["hostname"]: machine["ip"]})
        self.assertIn("-s 10.93.0.10 -d 100.64.1.2 -p tcp --dport 443 -j RETURN", firewall)
        self.assertNotIn("9443", firewall)
        self.assertEqual(config["serve"], self.serve)
        self.assertEqual(config["env"], self.env)

    def test_peer_access_preserves_webui_and_isolates_keys(self):
        keys = {"gaming": "a" * 64, "homelab": "b" * 64}
        compose, config, firewall = render(
            **SETTINGS, hermes_remote_machine={"hostname": "gaming.example.ts.net", "ip": "100.64.1.2"},
            hermes_peer_enabled=True, hermes_peer_keys=keys,
        )
        self.assertEqual(config["env"]["API_SERVER_KEY"], keys["homelab"])
        self.assertEqual(config["env"]["HERMES_PEER_GAMING_KEY"], keys["gaming"])
        for key in keys.values():
            self.assertNotIn(key, str((compose, config["serve"], config["managed"])))
        self.assertEqual(config["serve"]["TCP"], {"443": {"HTTPS": True}, "9443": {"HTTPS": True}})
        route = config["serve"]["Web"]["${TS_CERT_DOMAIN}:9443"]["Handlers"]["/"]
        self.assertEqual(route["Proxy"], "http://10.93.0.10:8377")
        rule = "-s 10.93.0.10 -d 100.64.1.2 -p tcp --dport 9443 -j RETURN"
        self.assertLess(firewall.index(rule), firewall.index("-d 100.64.0.0/10 -j DROP"))

    def test_peer_registry_preserves_manual_entries_and_converges(self):
        url = "https://gaming.example.ts.net:9443"
        doc = {"bot_peers": {"other": {"url": "https://other.example.ts.net"}}}
        self.assertTrue(reconcile(doc, url))
        self.assertFalse(reconcile(doc, url))
        self.assertTrue(reconcile(doc, ""))
        self.assertEqual(list(doc["bot_peers"]), ["other"])
        doc["bot_peers"]["gaming"] = {"url": "https://manual.example.ts.net"}
        self.assertFalse(reconcile(doc, ""))
        with self.assertRaises(ValueError):
            reconcile(doc, url)

    def test_firewall_opens_one_lan_endpoint_for_hermes_before_blocking_the_lan(self):
        rules = [line.strip() for line in self.firewall.splitlines() if "-A HOMELAB-CONTAINER-EGRESS" in line]
        allowed = [index for index, rule in enumerate(rules) if "--dport" in rule]
        self.assertEqual(len(allowed), 1)
        self.assertIn("-s 10.93.0.10 -d 192.0.2.10 -p tcp --dport 8080 -j RETURN", rules[allowed[0]])
        self.assertLess(allowed[0], min(index for index, rule in enumerate(rules) if rule.endswith("-j DROP")))

    def test_firewall_opens_nothing_when_hermes_is_disabled(self):
        *_, firewall = render(**SETTINGS | {"hermes_enabled": False})
        self.assertNotIn("--dport", firewall)


if __name__ == "__main__":
    unittest.main()
