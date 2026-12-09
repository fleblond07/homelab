import unittest
from pathlib import Path

import yaml
from jinja2 import Environment, FileSystemLoader, StrictUndefined


ROOT = Path(__file__).resolve().parents[1]
ROLE = ROOT / "roles/docker"


class ComposeAppUpdates(unittest.TestCase):
    def setUp(self):
        self.env = Environment(loader=FileSystemLoader(ROLE / "templates"), undefined=StrictUndefined)
        defaults = yaml.safe_load((ROLE / "defaults/main.yml").read_text())
        self.context = {key: value for key, value in defaults.items() if key.startswith(("docker_compose_app_", "docker_client_"))}
        self.context.update(
            docker_compose_app_project="homelab-beer-festival",
            docker_compose_app_file="/srv/homelab/compose/beer-festival/compose.yml",
        )

    def render(self, name):
        return self.env.get_template(name + ".j2").render(self.context)

    def test_service_pulls_every_profile_then_restarts_the_default_services(self):
        service = self.render("homelab-compose-update@.service")
        self.assertIn("EnvironmentFile=/etc/homelab/compose-apps/%i.env", service)
        self.assertIn("Environment=DOCKER_CONFIG=/root/.docker", service)
        self.assertIn("ExecStart=/usr/bin/docker compose --profile * pull --quiet\n", service)
        self.assertIn("ExecStart=/usr/bin/docker compose up -d --wait --wait-timeout ${WAIT_TIMEOUT}\n", service)
        self.assertIn("ExecStartPost=/usr/bin/docker image prune --force", service)

    def test_timer_runs_daily(self):
        timer = self.render("homelab-compose-update@.timer")
        self.assertIn("OnCalendar=*-*-* 04:00:00", timer)
        self.assertIn("Persistent=true", timer)

    def test_env_file_names_the_compose_project(self):
        self.assertEqual(
            self.render("compose-app.env").splitlines(),
            [
                "COMPOSE_PROJECT_NAME=homelab-beer-festival",
                "COMPOSE_FILE=/srv/homelab/compose/beer-festival/compose.yml",
                "WAIT_TIMEOUT=300",
            ],
        )


if __name__ == "__main__":
    unittest.main()
