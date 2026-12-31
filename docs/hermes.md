# Hermes personal assistant

Hermes runs on the homelab and is reachable only from the tailnet. It uses a
private language model first, and a cloud model through OpenRouter when the
private one is unavailable. It returns to the private model by itself.

Qwen uses low reasoning effort by default. Hermes sends conversation history
to OpenRouter for compression even when Qwen is available. Compression requests
disable reasoning and use the same model as chat fallback (GLM 5.3 Flash by
default). Both paths can incur charges. Changing `hermes_fallback_model`
changes both routes.

The configured compression threshold is 65%, with a 20% target ratio. Hermes
applies a minimum trigger for small contexts. With the current 65,536-token
window, the effective trigger can still be 55,705 tokens (85%).

## Settings

Store deployment settings, including addresses and the certificate, in Vault.

```sh
ansible-vault edit inventories/production/group_vars/all/vault.yml
```

```yaml
hermes_enabled: true
hermes_model_endpoint: <IPv4 address>:<port>
hermes_model_api_key: ...
hermes_model_certificate: |
  -----BEGIN CERTIFICATE-----
  ...
  -----END CERTIFICATE-----
hermes_openrouter_api_key: ...
hermes_tailscale_auth_key: ...
```

The Tailscale key is needed for the first deployment only. Other settings are in
`roles/hermes/defaults/main.yml`.

## Deploy, update or rotate a key

```sh
ansible-playbook playbooks/hermes.yml --ask-vault-pass
ansible-playbook playbooks/hermes_validate.yml --ask-vault-pass
```

The second playbook checks both models and never prints keys. To rotate a key or
the certificate, change it in Vault and deploy again. Data is kept.

## First sign-in

Run once on the homelab. The web page stays closed until this is done.

```sh
sudo docker exec -it homelab-hermes hermes auth add nous
sudo docker exec homelab-hermes hermes webapp register
sudo docker restart homelab-hermes
```

In the phone app, choose the self-hosted server, then Direct, and enter the
address shown at the end of the deployment, without a port.

## Optional gaming PC connection

Set `hermes_remote_machine` in Vault or in the ignored controller-local file
`inventories/production/group_vars/all/hermes_machine.local.yml`. Deploy from
a controller that has these settings. A checkout without them defaults to
no remote access.

```yaml
hermes_remote_machine:
  hostname: gaming.example.ts.net
  ip: 100.64.1.2
```

This maps the Tailscale name inside Hermes and allows TCP 443 from that
container to the specified address. Add the PC's HTTPS URL and session
token under Machines in the WebUI.

For direct messages with the browser closed, also set `hermes_peer_enabled: true`
and supply `hermes_peer_keys` in Vault. Use two different 64-character lowercase
hex keys. The `gaming` key must match Jarvis's profile API_SERVER_KEY on the PC.
The `homelab` key authenticates to the homelab API and must match the PC's
HERMES_PEER_HOMELAB_KEY. These grant API access. Keep them separate from the
WebUI token and out of Git in plaintext.

On the PC enable profile multiplexing, bind the gateway API to loopback
on port 8377, and use Tailscale Serve on HTTPS 9443 for that listener.
Register the homelab's Tailscale HTTPS URL on 9443 as peer `homelab`.
After deployment, check `hermes peer list` on both machines. Address Jarvis
as `gaming/jarvis`. The WebUI mention `jarvis@gaming` uses the browser relay.

To disable direct messaging, set `hermes_peer_enabled: false` and redeploy.
This removes the managed peer, API credentials, 9443 route and firewall
exception on the homelab. Disable the PC listener separately with
`sudo tailscale serve --https=9443 off` if no other peer uses it.

## Troubleshooting

```sh
sudo docker ps --filter name=homelab-hermes
sudo docker logs --tail 50 homelab-hermes
sudo docker logs --tail 50 homelab-hermes-tailscale
```
