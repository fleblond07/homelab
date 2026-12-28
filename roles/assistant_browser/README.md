# Headless assistant tools

The browser alone uses [Playwright v1.66.1 seccomp](https://raw.githubusercontent.com/microsoft/playwright/v1.66.1/utils/docker/seccomp_profile.json)
(upstream SHA-256 `cc3e61cabda6bbc1e53e54d27ba4d55a9d3be829b6dd1a596f4a7b31b1cc7849`).
The only policy change is removing the `CAP_SYS_CHROOT` condition from the `chroot` rule:
Chromium needs the syscall inside its user namespace. Kernel permission checks still apply.
This replaces Docker's default filter, allowing namespace operations; do not reuse it for unrelated services.
Review the entire profile when updating Playwright or Docker. The policy checksum label makes Compose
recreate the browser on policy changes without rebuilding the image. After startup Ansible also runs
a bounded sandbox launch probe; failure stops deployment but does not roll back the service.

Standalone opt-in role; no playbook application without approval. Use Docker Engine 25+ and Compose 2.20.2+ with a functional non-root Chromium sandbox. Configure `assistant_browser_enabled: true` and `assistant_browser_source` as an absolute reviewed controller checkout. Only Dockerfile, .dockerignore and ao/*.py are staged. All registered modules must be trusted.

In the existing encrypted inventory Vault, define `vault_assistant_browser_providers` as a mapping keyed by provider ID, each containing nonempty string fields `username` and `password`. Use the Vault editor, never CLI arguments, plaintext inventory, Git or chat. No live credentials are bundled. On the host, Ansible writes a decrypted 0400 UID 1000 JSON file in a restricted directory mounted read-only. Exclude secrets and the persistent browser profiles from ordinary backups. Rotate secrets through Vault and reapply with approval. Revoke the old session and clear its profile before switching accounts.

No network service or Docker socket is exposed. Use a restricted operator to run `docker exec assistant-browser python -m ao health`; do not give an agent arbitrary Docker access. Run one job per provider at a time. The health check launches a disposable sandboxed browser without a retailer login. If it fails, stop; do not grant privileges or disable sandboxing.

With approval, test initial deployment, unchanged rerun, stopped-service recovery, secret rotation and failed startup using disposable data. Verify a new module changes the image revision, and secret rotation alone does not. Rebuilds can interrupt active jobs. To stop, use Compose down in /opt/assistant-browser with approval; profiles and secrets remain until intentionally removed. Disabling the flag only skips provisioning.

## Opt-in cart reader (Linux)

Use a clean checkout of the reviewed, merged application revision containing `ao/reader.py`. Do not deploy the previous image. Keep the two checkouts as siblings on the trusted controller. Set the `coursesu` entry in `vault_assistant_browser_providers` with the Vault editor only. Keep the controller's existing secure Vault identity configuration. The role does not create, discover or rotate real passwords.

From the infrastructure checkout, after both branches have merged:

```sh
export AO_SOURCE="$(cd ../AO && pwd -P)"
git -C "$AO_SOURCE" status --short
git -C "$AO_SOURCE" rev-parse HEAD
ansible-playbook playbooks/assistant_browser.yml --check -e assistant_browser_enabled=true -e assistant_browser_cart_reader_enabled=true -e "assistant_browser_source=$AO_SOURCE"
```

Stop on local changes, missing credentials or an unreviewed revision. Approval is required for each apply. First provision the browser only. Verify health, non-root sandbox startup, and that an unauthenticated read stops. Never use login as a cart probe. A verified pre-existing retailer session is required. Establishing one is a separate approval decision because authentication can affect carts.

Second, set `hermes_cart_reader_enabled: true` in the gateway inventory only if the shared gateway trust boundary is acceptable. Run `ansible-playbook playbooks/hermes.yml --check` from the controller, review the entire plan and get approval before applying; this can restart Hermes. Both roles use the gateway UID/GID (10000 by default). A setgid directory gives the socket its group. The browser checks peer UID as well. **Any process with the same gateway UID and mount can read cart items**, not just one assistant profile. There is no Docker socket or provider profile/credential mount on the gateway.

After approval and deployment the only client command is `python3 /etc/hermes/cart_reader.py`. Treat item names as untrusted text. On errors stop; never retry login, cart updates or checkout. To revoke access, disable the gateway flag and reconcile Hermes with approval; this removes the socket mount. The client file alone grants no access.
