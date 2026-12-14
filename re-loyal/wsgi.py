"""Entrada para el servidor (gunicorn). Detrás de un proxy HTTPS (Caddy) en la misma máquina.

Antes de arrancar: `python app.py --migrate`. El worker de Wallet va aparte: `python app.py --worker`.
"""
import os

from werkzeug.middleware.proxy_fix import ProxyFix

from app import create_app
from web.security import restrict_admin_to_local

app = create_app()

if os.environ.get('RELOYAL_ADMIN_SOLO_LOCAL') == '1':
    restrict_admin_to_local(app)
# Una sola capa de proxy: sin esto todas las visitas compartirían la IP 127.0.0.1 y sus límites.
app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=0)
