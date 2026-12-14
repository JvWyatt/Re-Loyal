"""Políticas HTTP compartidas: CSRF y cabeceras de seguridad."""
import hmac
import hashlib
import secrets

from flask import abort, g, request, session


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


def restrict_admin_to_local(app):
    """Servidor público: la administración de la plataforma solo desde la propia máquina (túnel SSH)."""
    @app.before_request
    def admin_only_local():
        if request.path.startswith('/admin') and request.host.split(':')[0] not in ('127.0.0.1', 'localhost'):
            abort(403)


def install_security(app, config):
    @app.after_request
    def security_headers(response):
        # Las imágenes de progreso son públicas, sin datos personales y con URL versionada: se pueden cachear.
        if not (request.path.startswith('/art/') and response.status_code == 200):
            response.headers['Cache-Control'] = 'no-store'
        response.headers['Referrer-Policy'] = 'no-referrer'
        response.headers['X-Content-Type-Options'] = 'nosniff'
        # El producto no usa cámara, micrófono ni ubicación: se niegan de forma explícita.
        response.headers['Permissions-Policy'] = (
            'accelerometer=(), camera=(), geolocation=(), gyroscope=(), microphone=(), payment=(), usb=()')
        # Solo sobre HTTPS: en HTTP el navegador ignora la cabecera y en LAN no aplica.
        if request.is_secure:
            response.headers['Strict-Transport-Security'] = 'max-age=31536000'
        response.headers['Content-Security-Policy'] = (
            "default-src 'self'; img-src 'self' data: blob: https:; media-src 'self' blob:; style-src 'self' 'unsafe-inline'; "
            "script-src 'self'; connect-src 'self'; frame-ancestors 'none'; "
            "base-uri 'self'; form-action 'self'")
        return response
