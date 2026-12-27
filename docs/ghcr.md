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

## Optional weekly festival and brewery research

Deploy a release containing the Codex scraper and matching backend first.
Set `beer_festival_scraper_enabled: true` and store a random
`beer_festival_scraper_token` (32+ characters) in Vault. Leave
`beer_festival_scraper_schedule_enabled` false. Run
`ansible-playbook playbooks/beer_festival.yml --ask-vault-pass`.

On the server sign in with ChatGPT and verify the login. Treat the private
directory under `data/beer-festival/codex` as a credential. Never commit it.

```sh
cd /srv/homelab/compose/beer-festival
sudo docker compose --env-file release.env -p beer-festival --profile scraper run --rm --no-deps --entrypoint codex scraper login --device-auth
sudo docker compose --env-file release.env -p beer-festival --profile scraper run --rm --no-deps --entrypoint codex scraper login status
```

Set `beer_festival_scraper_schedule_enabled: true` and rerun the playbook.
The timer runs Mondays at 02:00 Paris time. It skips missed runs after
downtime. Use `sudo systemctl list-timers homelab-beer-festival-scraper.timer`
and `sudo journalctl -u homelab-beer-festival-scraper.service -n 40`.
Sign in again if authentication expires. Check proposals at `/admin`.

The defaults allow 60 attempts including one retry per job and stop starting
turns after 3 million reported tokens. Adjust `beer_festival_scraper_max_calls`,
`beer_festival_scraper_retries` and `beer_festival_scraper_max_tokens` as needed.
A running turn can exceed the token threshold. Partial failures mark the unit
failed even if some proposals arrived. Disable scheduling and rerun the playbook
before rolling back to a release without Codex support.

## Slack Bot

Beer Festival can be deployed independently. Leave `slack_bot_enabled` false
until the Slack Bot image is published and accessible. For a private package
set `docker_ghcr_username` and store `docker_ghcr_token` in Vault.

Set `slack_bot_doppler_token` and `slack_bot_doppler_project` in Vault and
check `slack_bot_doppler_config` before enabling the role. Run
`ansible-playbook playbooks/slack_bot.yml --ask-vault-pass` and then rerun
the Cloudflare tunnel playbook if the tunnel should reach this service.

## Beer Festival PostgreSQL backups

The Beer Festival and backup playbooks install a daily 02:30 UTC timer when
Beer Festival is enabled. The last 14 verified dumps are kept locally in
`/srv/homelab/backups/beer-festival/daily`. Manual dumps outside this
directory are untouched. A complete pg_restore decode is required before
rotation. Local copies do not protect against disk loss.

Run a backup and inspect the schedule on the server with these commands.

```sh
sudo systemctl start homelab-beer-festival-backup.service
sudo journalctl -u homelab-beer-festival-backup.service -n 10
systemctl list-timers homelab-beer-festival-backup.timer
```

## Optional Beer Festival recap email

Put this mapping in the encrypted production Vault with a dedicated SMTP
account. Use port 587 for STARTTLS or 465 for implicit TLS.

```yaml
beer_festival_scraper_mail:
  host: smtp.example.org
  port: 587
  username: reports@example.org
  password: "replace-in-vault"
  sender: reports@example.org
  recipient: admin@example.org
```

Apply with `ansible-playbook playbooks/beer_festival.yml --ask-vault-pass`.
Run `sudo /usr/local/sbin/beer-festival-recap.py --test` on the server to
send a test without running research.

The host sends one plain-text recap when the scraper service exits, including
partial runs and timeouts. Manual Docker runs do not send mail. Source links
come from web research and require verification. The API returns aggregate
queue counts, so the detailed candidate list can include skipped duplicates.
No message can be sent if the host is offline or SMTP fails. Check
`sudo journalctl -u homelab-beer-festival-scraper.service -n 40` for delivery
failures. Remove the mapping and reapply to disable email and delete the
root-only SMTP config.
