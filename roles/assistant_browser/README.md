# Optional supervised browser

Standalone playbook only. No inventory changes. Obtain explicit owner approval before any playbook execution, including check mode. Requires Docker Compose v2. Set `assistant_browser_enabled: true` and `assistant_browser_source` to an absolute, trusted, reviewed checkout on the controller. The Dockerfile runs build commands as root; verify the revision before use. The role stages only the listed files, not Git credentials. Rebuilding can interrupt a session.

The image must run as 1000:1000, with its desktop bound only to container loopback. No ingress, shared networks, Docker socket or host ports are required. Use only a trusted operator over SSH and docker exec for desktop access; do not grant the assistant Docker or sudo privileges. Browser data is sensitive; exclude /opt/assistant-browser/profile from ordinary backups.

After an approved deployment, verify the container has no published ports and smoke-test the desktop before login. To roll back, an authorized operator can use `docker compose down` in `/opt/assistant-browser`; the profile is retained. Disabling the flag skips provisioning, not removal.
