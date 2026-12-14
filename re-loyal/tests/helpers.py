"""Utilidades de pruebas: solo ejemplos públicos y transporte simulado."""
from pathlib import Path
from unittest.mock import MagicMock

from dotenv import dotenv_values

IMAGE_VARIABLES = ('GOOGLE_WALLET_LOGO_URL', 'GOOGLE_WALLET_STAMP_EMPTY_URL',
                   'GOOGLE_WALLET_STAMP_NORMAL_URL', 'GOOGLE_WALLET_STAMP_FINAL_URL')


def gol_dorado_image_env():
    values = dotenv_values(Path(__file__).resolve().parents[1] / '.env.example')
    return {key: values[key] for key in IMAGE_VARIABLES}


def response(status):
    result = MagicMock()
    result.status_code = status
    return result


def mock_session(monkeypatch, statuses, object_data=None, class_status='APPROVED', legacy_object=False):
    session = MagicMock()
    codes = iter(statuses)
    stored = {}

    def request(method, url, **kwargs):
        result = response(next(codes))
        body = kwargs.get('json', {})
        if method == 'POST' and 'loyaltyObject' in url and 200 <= result.status_code < 300:
            stored.update(body)
        if 'loyaltyClass/' in url:
            data = {'id': url.rsplit('/', 1)[1], 'reviewStatus': class_status}
        elif 'loyaltyClass' in url and method == 'POST':
            data = {**body, 'reviewStatus': class_status}
        elif 'loyaltyObject' in url:
            data = object_data if object_data is not None else (body or stored)
        else:
            data = {}
        if legacy_object and 'loyaltyObject' in url and data:
            data = {**data, 'state': 'active', 'barcode': {**data.get('barcode', {}), 'type': 'qrCode'}}
        result.json.return_value = data
        return result

    session.request.side_effect = request
    monkeypatch.setattr('services.google_wallet.AuthorizedSession', lambda credentials, **kwargs: session)
    session.__enter__.return_value = session
    return session


def add_stamps(store, bid, cid, actor_id, count):
    """Atajo de pruebas: acumula sellos sin esperar un día por sello (se registran como prueba)."""
    from datetime import date, timedelta
    from uuid import uuid4
    from services.loyalty_programs import LoyaltyPrograms
    with store.repo.transaction() as db:
        card = store._card(db, bid, cid)
        for index in range(count):
            day = (date.today() - timedelta(days=index + 1)).isoformat()
            db.execute('INSERT INTO movements VALUES(?,?,?,?,?,?,?,?,?,?,?)',
                       (uuid4().hex, bid, cid, 'stamp', day, actor_id, day + 'T12:00:00+00:00',
                        1, card['cycle'], 1, uuid4().hex))
        db.execute('''UPDATE cards SET stamps=stamps+?,version=version+1,wallet_state=?,next_attempt=0
            WHERE business_id=? AND id=?''', (count, 'pending' if store.config.mode == 'real' else 'disabled', bid, cid))
        LoyaltyPrograms(store).reward(db, store._card(db, bid, cid))
        store.event(db, bid, cid, 'stamp')
        store.queue_card(db, bid, cid)
