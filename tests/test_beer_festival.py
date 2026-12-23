import unittest
from pathlib import Path

import yaml
from ansible.plugins.filter.core import FilterModule
from jinja2 import Environment, FileSystemLoader, StrictUndefined


ROOT = Path(__file__).resolve().parents[1]
ROLE = ROOT / "roles/beer_festival"


class BeerFestivalTemplates(unittest.TestCase):
    def setUp(self):
        self.env = Environment(loader=FileSystemLoader(ROLE / "templates"), undefined=StrictUndefined)
        filters = FilterModule().filters()
        self.env.filters.update({name: filters[name] for name in ("to_json", "bool")})
        self.context = yaml.safe_load((ROLE / "defaults/main.yml").read_text())
        self.context.update(
            beer_festival_database_password="p" * 24,
            beer_festival_jwt_secret="j" * 40,
            beer_festival_scraper_token="s$" * 20,
        )
        for _ in range(3):
            for key, value in self.context.items():
                if isinstance(value, str) and "{{" in value:
                    self.context[key] = self.env.from_string(value).render(self.context)

    def render(self, name):
        return self.env.get_template(name + ".j2").render(self.context)

    def test_services_pull_published_images(self):
        compose = yaml.safe_load(self.render("compose.yml"))
        for name in ("backend", "frontend"):
            service = compose["services"][name]
            self.assertNotIn("build", service)
            self.assertEqual(service["image"], f"ghcr.io/fleblond07/beer-festival-{name}:" + "${APP_TAG:?Missing release tag}")

    def test_scraper_is_absent_by_default(self):
        compose = yaml.safe_load(self.render("compose.yml"))
        self.assertNotIn("scraper", compose["services"])
        self.assertNotIn("scraper", compose["networks"])
        self.assertNotIn("SCRAPER_TOKEN", compose["services"]["backend"]["environment"])
        self.assertEqual(compose["services"]["backend"]["networks"], ["database", "origin"])

    def test_enabled_scraper_runs_on_demand_with_secrets_and_hardening(self):
        self.context["beer_festival_scraper_enabled"] = True
        compose = yaml.safe_load(self.render("compose.yml"))
        scraper = compose["services"]["scraper"]
        backend = compose["services"]["backend"]
        self.assertEqual(scraper["profiles"], ["scraper"])
        self.assertEqual(scraper["image"], "ghcr.io/fleblond07/beer-festival-scraper:${APP_TAG:?Missing release tag}")
        self.assertNotIn("build", scraper)
        self.assertEqual(scraper["command"], ["-api", "http://backend:1337", "-model", "", "-max-calls", "60", "-max-tokens", "3000000", "-retries", "1", "-lineups", "-submit"])
        self.assertEqual(scraper["environment"]["SCRAPER_TOKEN"], "s$$" * 20)
        self.assertEqual(backend["environment"]["SCRAPER_TOKEN"], "s$$" * 20)
        self.assertEqual(scraper["networks"], ["scraper"])
        self.assertIn("scraper", backend["networks"])
        self.assertNotIn("database", scraper["networks"])
        self.assertEqual(scraper["user"], "10001:10001")
        self.assertIn("/srv/homelab/data/beer-festival/codex:/home/scraper/.codex", scraper["volumes"])
        self.assertTrue(scraper["read_only"])
        self.assertEqual(scraper["security_opt"], ["no-new-privileges:true"])
        self.assertEqual(scraper["cap_drop"], ["ALL"])
        self.assertNotIn("ports", scraper)
        self.assertFalse(compose["networks"]["scraper"])

    def test_recap_credentials_stay_out_of_compose_and_units(self):
        self.assertNotIn("ExecStopPost", self.render("homelab-beer-festival-scraper.service"))
        self.context["beer_festival_scraper_enabled"] = True
        self.context["beer_festival_scraper_mail"] = {"password": "do-not-export"}
        service = self.render("homelab-beer-festival-scraper.service")
        compose = self.render("compose.yml")
        self.assertNotIn("do-not-export", compose + service)
        self.assertIn("-json", yaml.safe_load(compose)["services"]["scraper"]["command"])
        self.assertIn("ExecStopPost=", service)
        self.assertIn("$$RUNTIME_DIRECTORY/report.json", service)

    def test_timer_and_service(self):
        service = self.render("homelab-beer-festival-scraper.service")
        timer = self.render("homelab-beer-festival-scraper.timer")
        self.assertIn("--profile scraper run --rm --no-deps scraper", service)
        self.assertIn("--env-file /srv/homelab/compose/beer-festival/release.env", service)
        self.assertIn("flock /run/lock/homelab-compose-beer-festival.lock", service)
        self.assertIn("TimeoutStartSec=2h", service)
        self.assertNotIn("TOKEN", service)
        self.assertIn("OnCalendar=Mon *-*-* 02:00:00 Europe/Paris", timer)
        self.assertIn("Persistent=false", timer)


if __name__ == "__main__":
    unittest.main()
