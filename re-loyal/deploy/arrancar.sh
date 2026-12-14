#!/usr/bin/env bash
# Comprueba permisos y arranca (o reinicia) web, worker y HTTPS.
set -euo pipefail
[[ $EUID -eq 0 ]] || { echo "Ejecuta con sudo."; exit 1; }
grep -q 'TU_ISSUER_ID' /etc/reloyal/env && { echo "Falta tu Issuer ID en /etc/reloyal/env"; exit 1; }
[[ -f /etc/reloyal/google-wallet.json ]] || { echo "Falta /etc/reloyal/google-wallet.json"; exit 1; }
chown root:reloyal /etc/reloyal/google-wallet.json && chmod 640 /etc/reloyal/google-wallet.json
systemctl enable --now reloyal-web reloyal-worker caddy
systemctl restart reloyal-web reloyal-worker caddy
sleep 5
systemctl --no-pager --lines=0 status reloyal-web reloyal-worker caddy | grep -E '●|Active:'
curl -fsS http://127.0.0.1:8000/healthz -H "Host: localhost" && echo
