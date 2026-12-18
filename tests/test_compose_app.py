import os
import subprocess
import tempfile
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
        self.assertIn("flock /run/lock/homelab-compose-%i.lock /usr/local/sbin/homelab-compose-update", service)
        self.assertNotIn("prune", service)

    def test_release_settings(self):
        self.context.update(docker_compose_app_release_image="example/backend", docker_compose_app_revision="a"*40)
        settings = self.render("compose-app.env")
        self.assertIn("RELEASE_IMAGE=example/backend", settings)
        self.assertIn("PINNED_REVISION=" + "a"*40, settings)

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


class ReleaseUpdate(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.active = self.root / "release.env"
        docker = self.root / "docker"
        docker.write_text("""#!/bin/bash
echo "${APP_TAG:-none} $*" >> "$LOG"
case "$*" in
  "image inspect "*)
    if [[ "$*" == *frontend* && "$MODE" == mismatch ]]; then echo wrong
    else echo "$REV"; fi ;;
  "compose --profile * config --images")
    echo postgres:17-alpine@sha256:123
    echo "example/backend:$APP_TAG"
    echo "example/frontend:$APP_TAG"
    echo "example/scraper:$APP_TAG" ;;
  "compose --profile * pull --quiet") [[ "$MODE" != pull-failed ]] ;;
  "compose up "*) [[ "$MODE" != unhealthy ]] ;;
esac
""")
        docker.chmod(0o755)

    def update(self, mode="ok", **opts):
        log = self.root / "calls"
        env = dict(PATH=f"{self.root}:/usr/bin:/bin", LOG=str(log), MODE=mode, REV="a"*40,
                   COMPOSE_FILE=str(self.root / "compose.yml"), RELEASE_IMAGE="example/backend", WAIT_TIMEOUT="60")
        result = subprocess.run(["bash", ROLE / "files/homelab-compose-update"], env=env | opts, capture_output=True)
        self.assertEqual(result.returncode == 0, mode == "ok", result.stderr)
        return log.read_text()

    def test_one_revision_for_all_profiles(self):
        calls = self.update()
        self.assertEqual(calls.count("pull --quiet example/backend:latest"), 1)
        self.assertEqual(calls.count("image inspect"), 4)
        self.assertIn("sha-" + "a"*40 + " compose up -d --pull never", calls)
        self.assertEqual(self.active.read_text(), "APP_TAG=sha-" + "a"*40 + "\n")

    def test_pin_skips_latest(self):
        calls = self.update(PINNED_REVISION="b"*40, REV="b"*40)
        self.assertNotIn(":latest", calls)
        self.assertIn("sha-" + "b"*40, self.active.read_text())

    def test_preflight_failures_do_not_restart(self):
        self.active.write_text("unchanged")
        for mode, revision in [("invalid", "unknown"), ("mismatch", "a"*40), ("pull-failed", "a"*40)]:
            calls = self.update(mode, REV=revision)
            self.assertNotIn("compose up", calls)
            self.assertEqual(self.active.read_text(), "unchanged")

    def test_health_failure_restores_prior_tag(self):
        old = "APP_TAG=sha-" + "c"*40
        self.active.write_text(old)
        calls = self.update("unhealthy")
        self.assertIn(f"none compose --env-file {self.active} up", calls)
        self.assertEqual(self.active.read_text(), old)

    def test_single_image_app_needs_no_release_metadata(self):
        calls = self.update(RELEASE_IMAGE="")
        self.assertIn("compose pull --quiet", calls)
        self.assertNotIn("image inspect", calls)
        self.assertFalse(self.active.exists())


if __name__ == "__main__":
    unittest.main()
