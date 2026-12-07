"""Opt-in: estas pruebas crean recursos reales y no los eliminan."""
import os
from uuid import NAMESPACE_URL, uuid5

import pytest

from config import Config
from services.card_service import identifiers, validate
from services.google_wallet import GoogleWallet


@pytest.mark.integration
@pytest.mark.skipif(os.getenv('RUN_WALLET_INTEGRATION') != '1',
                    reason='Requiere autorización explícita y credenciales reales')
def test_live_prepare(card):
    config = Config()
    assert config.diagnostic()['ready'], 'Configura modo real antes de ejecutar la integración'
    card = validate(card)
    ids = identifiers(card, config)
    # Una sola tarjeta técnica por versión del programa; reejecutar no crea otra.
    ids['customer_id'] = str(uuid5(NAMESPACE_URL, 're-loyal:integration:customer:' + ids['class_id']))
    ids['object_id'] = config.issuer + '.' + uuid5(
        NAMESPACE_URL, 're-loyal:integration:object:' + ids['class_id']).hex
    link = GoogleWallet(config).prepare(card, ids)
    assert link.startswith('https://pay.google.com/gp/v/save/')
