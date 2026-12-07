import json
import html
import re

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

from config import Config


def form_tokens(client, response=None):
    response = response or client.get('/')
    with client.session_transaction() as state:
        csrf = state['csrf']
    issuance = re.search(r'name="issuance" value="([^"]+)"', response.get_data(as_text=True)).group(1)
    return {'csrf': csrf, 'issuance': html.unescape(issuance)}


@pytest.fixture
def card():
    return {'business': 'Café Oliva', 'customer': 'Alex', 'email': '',
            'description': 'Vuelve por más', 'primary': '#183E37', 'secondary': '#D9E9B4',
            'stamps': '8', 'reward': 'Un café gratis'}


@pytest.fixture
def account():
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    return {'type': 'service_account', 'project_id': 'test-local',
            'private_key_id': 'test-key', 'client_email': 'test@test-local.iam.gserviceaccount.com',
            'token_uri': 'https://oauth2.googleapis.com/token',
            'private_key': key.private_bytes(serialization.Encoding.PEM,
                                           serialization.PrivateFormat.PKCS8,
                                           serialization.NoEncryption()).decode()}


@pytest.fixture
def real_config(tmp_path, account):
    path = tmp_path / 'test-service-account.json'
    path.write_text(json.dumps(account), encoding='utf-8')
    return Config({'GOOGLE_WALLET_MODE': 'real', 'GOOGLE_WALLET_ISSUER_ID': '123456789',
                   'GOOGLE_WALLET_SERVICE_ACCOUNT_FILE': str(path),
                   'GOOGLE_WALLET_LOGO_URL': 'https://example.com/logo.png'})
