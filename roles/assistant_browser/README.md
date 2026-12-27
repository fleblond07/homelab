# Optional supervised browser

Standalone playbook only. No inventory changes. Check mode is permitted. Obtain explicit owner approval before applying changes. Requires Compose v2.20+ with `--wait-timeout`. Set `assistant_browser_enabled: true` and `assistant_browser_source` to an absolute, trusted, reviewed checkout on the controller. The Dockerfile runs build commands as root; verify the revision before use. The role stages only the listed files, not Git credentials. Rebuilding can interrupt a session.

The image must run as 1000:1000, with its desktop bound only to container loopback. No ingress, shared networks, Docker socket or host ports are required. Use only a trusted operator over SSH and docker exec for desktop access; do not grant the assistant Docker or sudo privileges. Browser data is sensitive; exclude /opt/assistant-browser/profile from ordinary backups.

After an approved deployment, verify the container has no published ports and smoke-test the desktop before login. To roll back, an authorized operator can use `docker compose down` in `/opt/assistant-browser`; the profile is retained. Disabling the flag skips provisioning, not removal.
Build tags derive from all staged input checksums. Missing images rebuild; unchanged inputs reuse the local image. Update the Dockerfile to refresh the base. Old revisions remain local for rollback. Health requires both an X display and the loopback VNC listener within 60 seconds, not a working retailer session.

Before production, use an approved disposable host/profile: verify the initial build and healthy state, rerun with no changes and compare image and container IDs, stop the container and verify recovery without a rebuild, then test a broken desktop startup and require deployment failure. Never use real credentials for these tests.
