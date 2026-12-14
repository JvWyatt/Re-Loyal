#!/usr/bin/env bash
# Primera instalación en Ubuntu. Uso:  sudo bash deploy/instalar.sh mi-subdominio.duckdns.org
# Requiere el repositorio ya clonado en /opt/reloyal. Se puede repetir sin perder datos.
set -euo pipefail
DOMINIO="${1:?Indica el dominio, por ejemplo mitienda.duckdns.org}"
[[ $EUID -eq 0 ]] || { echo "Ejecuta con sudo."; exit 1; }
[[ -d /opt/reloyal/re-loyal ]] || { echo "Clona primero el repositorio en /opt/reloyal."; exit 1; }
APP=/opt/reloyal/re-loyal

apt-get update
apt-get install -y python3-venv caddy sqlite3 git
id reloyal >/dev/null 2>&1 || useradd --system --home /var/lib/reloyal --shell /usr/sbin/nologin reloyal
install -d -o reloyal -g reloyal -m 750 /var/lib/reloyal /var/lib/reloyal/copias
install -d -o root -g reloyal -m 750 /etc/reloyal

if [[ ! -f /etc/reloyal/env ]]; then
  CLAVE="$(python3 -c 'import secrets;print(secrets.token_hex(32))')"
  sed -e "s/TU-SUBDOMINIO.duckdns.org/$DOMINIO/g" -e "s/GENERADA_POR_EL_INSTALADOR/$CLAVE/" \
      "$APP/deploy/env.server.example" > /etc/reloyal/env
  chown root:reloyal /etc/reloyal/env && chmod 640 /etc/reloyal/env
fi

python3 -m venv "$APP/.venv"
"$APP/.venv/bin/pip" install --upgrade pip
"$APP/.venv/bin/pip" install -r "$APP/requirements-server.txt"
install -m 644 "$APP/deploy/reloyal-web.service" "$APP/deploy/reloyal-worker.service" /etc/systemd/system/
printf '%s {\n    encode gzip\n    reverse_proxy 127.0.0.1:8000\n}\n' "$DOMINIO" > /etc/caddy/Caddyfile
systemctl daemon-reload

echo
echo "Instalado. Faltan tres pasos tuyos:"
echo " 1) Escribe tu Issuer ID:   sudo nano /etc/reloyal/env"
echo " 2) Sube la clave de Google a /etc/reloyal/google-wallet.json (ver docs/despliegue.md)"
echo " 3) Arranca:                sudo bash $APP/deploy/arrancar.sh"
