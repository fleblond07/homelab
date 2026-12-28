# Hermes personal assistant

Hermes runs on the homelab and is reachable only from the tailnet. It uses a
private language model first, and a cloud model through OpenRouter when the
private one is unavailable. It returns to the private model by itself.

Qwen uses low reasoning effort by default. Hermes sends conversation history
to OpenRouter for compression even when Qwen is available. Compression requests
disable reasoning and use the same model as chat fallback (GLM 4.7 Flash by
default). Both paths can incur charges. Changing `hermes_fallback_model`
changes both routes.

The configured compression threshold is 65%, with a 20% target ratio. Hermes
applies a minimum trigger for small contexts. With the current 65,536-token
window, the effective trigger can still be 55,705 tokens (85%).

## Settings

Everything specific to this installation lives in Vault, including addresses and
the certificate:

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

## Troubleshooting

```sh
sudo docker ps --filter name=homelab-hermes
sudo docker logs --tail 50 homelab-hermes
sudo docker logs --tail 50 homelab-hermes-tailscale
```
