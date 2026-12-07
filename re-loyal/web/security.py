"""Políticas HTTP compartidas. Loopback no sustituye autenticación SaaS."""
import hmac
import hashlib
import ipaddress
import secrets

from flask import abort, g, request, session

from services.lan_service import local_peer


class FormSecurityError(ValueError):
    pass


def csrf_token(key='csrf'):
    session.setdefault(key, secrets.token_urlsafe(32))
    return session[key]


def bound_csrf(token, business_id):
    return hmac.new(token.encode(), business_id.encode(), hashlib.sha256).hexdigest()


def require_csrf(key='csrf'):
    expected = session.get(key)
    if (expected and request.path.startswith('/business/') and getattr(g, 'user', None)
            and g.user['role'] == 'admin' and getattr(g, 'business_id', None)):
        expected = bound_csrf(expected, g.business_id)
    supplied = request.form.get('csrf', '')
    if not expected or not hmac.compare_digest(supplied.encode(), expected.encode()):
        raise FormSecurityError('Sesión inválida. Recarga el formulario.')


def require_local_operator():
    try:
        allowed = ipaddress.ip_address(request.remote_addr).is_loopback
    except (ValueError, TypeError):
        allowed = False
    if not allowed:
        abort(403, description='Área de pruebas del negocio disponible solo desde 127.0.0.1.')


def _operator_path(path):
    """Rutas de computadora, incluidos alias; el QR público queda fuera."""
    return (path == '/' or path == '/cards' or path.startswith('/cards/')
            or path == '/demo/' or path.startswith('/demo/operator')
            or path == '/business' or path.startswith('/business/'))


def install_security(app, config, lan_ip):
    @app.before_request
    def network_policy():
        if lan_ip:
            if config.mode != 'demo':
                abort(503)
            if not local_peer(request.remote_addr):
                abort(403)
            # Se comprueba la ruta porque un 405 no expone un endpoint Flask;
            # así el teléfono recibe 403 y no un mensaje de método permitido.
            if _operator_path(request.path) and not config.lan_business:
                require_local_operator()
            if request.path.startswith('/admin') or (request.path in ('/login', '/logout') and not config.lan_business):
                require_local_operator()

    @app.after_request
    def security_headers(response):
        response.headers['Cache-Control'] = 'no-store'
        response.headers['Referrer-Policy'] = 'no-referrer'
        response.headers['X-Content-Type-Options'] = 'nosniff'
        response.headers['Content-Security-Policy'] = (
            "default-src 'self'; img-src 'self' data: blob: https:; media-src 'self' blob:; style-src 'self' 'unsafe-inline'; "
            "script-src 'self'; connect-src 'self'; frame-ancestors 'none'; "
            "base-uri 'self'; form-action 'self'")
        return response
