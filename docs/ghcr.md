# Application image updates

## Beer Festival

Run from the controller after checking that you have a recent PostgreSQL backup.

```sh
ansible-playbook playbooks/beer_festival.yml --ask-vault-pass
```

Keep the existing `beer_festival_enabled: true`, database credentials and JWT
secret in inventory or Vault. The role reuses the PostgreSQL data directory.
The source checkout provides the database initialization files for new databases.
The public images do not require a GitHub token.

The deployment and daily timer use the same service. It reads the revision
label of the backend's promoted image, pulls the matching SHA tags for every
enabled application image, and checks their labels before starting Compose.
PostgreSQL stays pinned independently. The optional scraper shares the update
lock and uses the last successful release.

Run these checks on the host. The default timer runs at 04:00 host time
with up to ten minutes of jitter.

```sh
systemctl list-timers homelab-compose-update@beer-festival.timer
sudo journalctl -u homelab-compose-update@beer-festival.service -n 40
sudo cat /srv/homelab/compose/beer-festival/release.env
sudo docker ps --filter name=homelab-beer-festival
```

To update immediately, run
`sudo systemctl start homelab-compose-update@beer-festival.service`.

If startup fails, the service attempts to restore the previous local application
images using the last healthy tag. The service still reports failure. The first
migration from locally built images has no saved tag. This does not roll back
database changes, settings or secrets.

For a manual rollback, set `beer_festival_revision` to a previously published
40-character commit SHA in inventory and rerun the playbook. The timer respects
that pin. Clear the variable and rerun the playbook to follow releases again.

Keep `beer_festival_scraper_enabled` false unless the scraper image exists
and both `beer_festival_scraper_token` and `beer_festival_claude_oauth_token`
are configured in Vault.

## Slack Bot

Beer Festival can be deployed independently. Leave `slack_bot_enabled` false
until the Slack Bot image is published and accessible. For a private package
set `docker_ghcr_username` and store `docker_ghcr_token` in Vault.

Set `slack_bot_doppler_token` and `slack_bot_doppler_project` in Vault and
check `slack_bot_doppler_config` before enabling the role. Run
`ansible-playbook playbooks/slack_bot.yml --ask-vault-pass` and then rerun
the Cloudflare tunnel playbook if the tunnel should reach this service.
