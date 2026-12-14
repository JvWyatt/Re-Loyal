#!/usr/bin/env bash
# Ejecuta un comando de la aplicación con la configuración del servidor.
# Ejemplos:  sudo bash deploy/admin.sh --create-admin tu@correo.com
#            sudo bash deploy/admin.sh --check-wallet
set -euo pipefail
[[ $EUID -eq 0 ]] || { echo "Ejecuta con sudo."; exit 1; }
exec sudo -u reloyal bash -c 'set -a; . /etc/reloyal/env; set +a; cd /opt/reloyal/re-loyal; exec .venv/bin/python app.py "$@"' -- "$@"
