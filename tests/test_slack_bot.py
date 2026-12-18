import unittest
from pathlib import Path

import yaml
from ansible.plugins.filter.core import FilterModule
from jinja2 import Environment, FileSystemLoader, StrictUndefined


ROOT = Path(__file__).resolve().parents[1]
ROLE = ROOT / "roles/slack_bot"


class SlackBotTemplates(unittest.TestCase):
    def setUp(self):
        self.env = Environment(loader=FileSystemLoader(ROLE / "templates"), undefined=StrictUndefined)
        filters = FilterModule().filters()
        self.env.filters.update({name: filters[name] for name in ("to_json", "bool")})
        self.context = yaml.safe_load((ROLE / "defaults/main.yml").read_text())
        self.context.update(slack_bot_doppler_token="dp.st.prd.$ECRET", slack_bot_doppler_project="daily-learner")
        for _ in range(3):
            for key, value in self.context.items():
                if isinstance(value, str) and "{{" in value:
                    self.context[key] = self.env.from_string(value).render(self.context)

    def render(self, name):
        return self.env.get_template(name + ".j2").render(self.context)

    def test_tunnel_only_connects_when_enabled(self):
        role = ROOT / "roles/cloudflare_tunnel"
        defaults = yaml.safe_load((role / "defaults/main.yml").read_text())
        template = self.env.from_string((role / "templates/compose.yml.j2").read_text())
        for enabled in (False, True):
            config = yaml.safe_load(template.render(defaults, slack_bot_enabled=enabled))
            self.assertEqual("homelab-slack-bot" in config["networks"], enabled)
            self.assertEqual("homelab-slack-bot" in config["services"]["cloudflared"]["networks"], enabled)

    def test_compose_runs_published_image_hardened_with_persistent_data(self):
        compose = yaml.safe_load(self.render("compose.yml"))
        bot = compose["services"]["slack-bot"]
        self.assertEqual(bot["image"], "ghcr.io/fleblond07/slack-bot-daily-summary:latest")
        self.assertNotIn("build", bot)
        self.assertNotIn("ports", bot)
        self.assertEqual(bot["container_name"], "homelab-slack-bot")
        self.assertEqual(bot["user"], "10001:10001")
        self.assertEqual(bot["environment"]["DOPPLER_TOKEN"], "dp.st.prd.$$ECRET")
        self.assertEqual(bot["environment"]["DOPPLER_PROJECT"], "daily-learner")
        self.assertEqual(bot["environment"]["DOPPLER_CONFIG"], "prd")
        self.assertEqual(bot["environment"]["DATA_DIR"], "/data")
        self.assertEqual(bot["volumes"], ["/srv/homelab/data/slack-bot:/data"])
        self.assertTrue(bot["read_only"])
        self.assertEqual(bot["cap_drop"], ["ALL"])
        self.assertEqual(bot["security_opt"], ["no-new-privileges:true"])
        self.assertEqual(bot["networks"], ["origin"])
        self.assertEqual(compose["networks"]["origin"], {"external": True, "name": "homelab-slack-bot"})


if __name__ == "__main__":
    unittest.main()
