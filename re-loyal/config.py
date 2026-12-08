"""Configuración local. El diagnóstico nunca devuelve rutas ni secretos."""
import os
import re
import secrets
from pathlib import Path
from urllib.parse import urlparse

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent


class Config:
    def __init__(self, env=None):
        injected = env is not None
        if env is None:
            load_dotenv(BASE_DIR / '.env')
            env = os.environ
        self.environment = env.get('APP_ENV', 'test' if injected else 'development').strip().lower()
        if self.environment not in ('development', 'test', 'production'):
            raise ValueError('APP_ENV debe ser development, test o production.')
        self.legacy_mode = env.get('GOOGLE_WALLET_MODE', '').strip().lower()
        # Compatibilidad exclusiva de fixtures: el producto de desarrollo usa Google real.
        self.mode = (self.legacy_mode or 'demo') if self.environment == 'test' else 'real'
        self.test_tools = env.get('LOYALTY_TEST_TOOLS', '0') == '1'
        self.lan_business = False
        self.issuer = env.get('GOOGLE_WALLET_ISSUER_ID', '').strip()
        self.suffix = env.get('GOOGLE_WALLET_CLASS_SUFFIX', 'reloyal-demo').strip()
        path = Path(env.get('GOOGLE_WALLET_SERVICE_ACCOUNT_FILE') or
                    'credentials/google-wallet-service-account.json')
        self.credentials_file = path if path.is_absolute() else BASE_DIR / path
        self.logo = env.get('GOOGLE_WALLET_LOGO_URL', '').strip()
        # Recursos auxiliares para un futuro diseño compuesto; no son campos de Wallet.
        self.stamp_images = {
            state: env.get(f'GOOGLE_WALLET_STAMP_{state.upper()}_URL', '').strip()
            for state in ('empty', 'normal', 'final')
        }
        self.origins = [x.strip() for x in env.get(
            'GOOGLE_WALLET_ORIGINS', 'http://127.0.0.1:5000').split(',') if x.strip()]
        self.explicit_secret = bool(env.get('SECRET_KEY'))
        self.secret = env.get('SECRET_KEY') or (secrets.token_hex(32) if self.environment == 'test' else '')
        self.public_base = env.get('PUBLIC_BASE_URL', '').strip().rstrip('/')
        self.asset_base = env.get('PUBLIC_ASSET_BASE_URL', '').strip().rstrip('/')
        self.push_enabled = env.get('PWA_PUSH_ENABLED', '0') == '1'
        vapid = Path(env.get('PWA_VAPID_PRIVATE_KEY_FILE') or BASE_DIR / 'instance' / 'vapid-private.pem')
        self.vapid_file = vapid if vapid.is_absolute() else BASE_DIR / vapid
        self.vapid_subject = env.get('PWA_VAPID_SUBJECT', '').strip()
        database = Path(env.get('PLATFORM_DATABASE') or BASE_DIR / 'instance' / 'platform.sqlite3')
        self.database = database if database.is_absolute() else BASE_DIR / database
        self.secret_file = self.database.parent / 'session.key'
        if not self.secret and self.secret_file.is_file() and not self.secret_file.is_symlink():
            self.secret = self.secret_file.read_text().strip()
        for value in (self.public_base, self.asset_base):
            if value and not self.valid_url(value, origin=True):
                raise ValueError('PUBLIC_BASE_URL y PUBLIC_ASSET_BASE_URL deben ser orígenes válidos.')
        if self.asset_base and not self.asset_base.startswith('https://'):
            raise ValueError('PUBLIC_ASSET_BASE_URL debe ser HTTPS público.')
        try:
            self.port = int(env.get('PORT', '5000'))
            if not 1 <= self.port <= 65535:
                raise ValueError
        except (ValueError, TypeError):
            raise ValueError('PORT debe ser un entero entre 1 y 65535.') from None

    def ensure_session_key(self):
        if self.environment == 'production' and not self.explicit_secret:
            raise ValueError('Producción requiere SECRET_KEY estable y privada.')
        if self.secret:
            return
        self.secret_file.parent.mkdir(parents=True, exist_ok=True)
        try:
            fd = os.open(self.secret_file, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        except FileExistsError:
            if self.secret_file.is_symlink():
                raise ValueError('session.key no puede ser un enlace simbólico.') from None
        else:
            with os.fdopen(fd, 'w') as handle:
                handle.write(secrets.token_hex(32))
        self.secret = self.secret_file.read_text().strip()
        if len(self.secret) < 32:
            raise ValueError('Clave de sesión persistente inválida; revisa session.key sin borrarla automáticamente.')

    def validate_runtime(self):
        if self.environment == 'production':
            if not self.explicit_secret or len(self.secret) < 32:
                raise ValueError('Producción requiere una SECRET_KEY estable de al menos 32 caracteres.')
            if self.test_tools:
                raise ValueError('Las herramientas de pruebas están bloqueadas en producción.')
            if not self.public_base.startswith('https://'):
                raise ValueError('Producción requiere PUBLIC_BASE_URL HTTPS.')
        if self.mode == 'real':
            if not re.fullmatch(r'[0-9]+', self.issuer):
                raise ValueError('Configura GOOGLE_WALLET_ISSUER_ID antes de iniciar.')
            if not re.fullmatch(r'[A-Za-z0-9_.-]{1,80}', self.suffix):
                raise ValueError('Sufijo Wallet inválido.')
            if not self.credentials_file.is_file():
                raise ValueError('Configura el archivo privado de cuenta de servicio antes de iniciar.')
            if not self.origins or any(not self.valid_url(x, origin=True) for x in self.origins):
                raise ValueError('Orígenes web inválidos.')

    @staticmethod
    def valid_url(value, *, origin=False):
        try:
            url = urlparse(value)
            return bool(url.hostname and url.port != 0 and not url.username and not url.password
                        and not any(c.isspace() or ord(c) < 32 for c in value)
                        and url.scheme in (('http', 'https') if origin else ('https',))
                        and (not origin or (not url.path and not url.query and not url.fragment)))
        except ValueError:
            return False

    def diagnostic(self, logo=None):
        issues = []
        if self.mode not in ('demo', 'real'):
            issues.append('Modo desconocido: utiliza demo o real.')
        if not re.fullmatch(r'[0-9]+', self.issuer):
            issues.append('Issuer ID pendiente o inválido.')
        if not self.credentials_file.is_file():
            issues.append('Archivo de credenciales pendiente.')
        if not re.fullmatch(r'[A-Za-z0-9_.-]{1,80}', self.suffix):
            issues.append('Sufijo de clase inválido.')
        if not self.valid_url(self.logo if logo is None else logo):
            issues.append('Configura un logotipo público HTTPS del comercio.')
        if not self.origins or any(not self.valid_url(x, origin=True) for x in self.origins):
            issues.append('Orígenes web inválidos.')
        return {'mode': self.mode, 'issuer_configured': bool(re.fullmatch(r'[0-9]+', self.issuer)),
                'credentials_detected': self.credentials_file.is_file(),
                'ready': self.mode == 'real' and not issues, 'issues': issues,
                'authorization': 'No comprobada; se verifica al preparar la tarjeta.'}
