#!/usr/bin/env bash
# Publicar una versión nueva:  sudo bash deploy/actualizar.sh
# Copia la base antes, trae el código de GitHub, instala dependencias y reinicia.
set -euo pipefail
[[ $EUID -eq 0 ]] || { echo "Ejecuta con sudo."; exit 1; }
APP=/opt/reloyal/re-loyal
BASE=/var/lib/reloyal/platform.sqlite3
if [[ -f $BASE ]]; then
  sudo -u reloyal sqlite3 "$BASE" ".backup '/var/lib/reloyal/copias/platform-$(date +%Y%m%d-%H%M%S).sqlite3'"
fi
git -C /opt/reloyal pull --ff-only
"$APP/.venv/bin/pip" install -q -r "$APP/requirements-server.txt"
install -m 644 "$APP/deploy/reloyal-web.service" "$APP/deploy/reloyal-worker.service" /etc/systemd/system/
systemctl daemon-reload
bash "$APP/deploy/arrancar.sh"
