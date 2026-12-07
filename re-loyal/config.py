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
        if env is None:
            load_dotenv(BASE_DIR / '.env')
            env = os.environ
        self.mode = env.get('GOOGLE_WALLET_MODE', 'demo').strip().lower()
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
        self.secret = env.get('SECRET_KEY') or secrets.token_hex(32)
        self.public_base = env.get('PUBLIC_BASE_URL', '').strip().rstrip('/')
        self.asset_base = env.get('PUBLIC_ASSET_BASE_URL', '').strip().rstrip('/')
        database = Path(env.get('PLATFORM_DATABASE') or BASE_DIR / 'instance' / 'platform.sqlite3')
        self.database = database if database.is_absolute() else BASE_DIR / database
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
