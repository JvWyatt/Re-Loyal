import re
from uuid import UUID

import pytest

from app import create_app
from config import Config
from services.card_service import ValidationError, identifiers, qr_data, validate
from tests.conftest import form_tokens


def test_validation(card):
    result = validate(card)
    assert result['stamps'] == 8 and result['email'] == ''


@pytest.mark.parametrize('key,value', [
    ('business', ''), ('business', ' '), ('business', 'x' * 81), ('customer', ''),
    ('description', 'x' * 301), ('reward', ''), ('reward', 'x' * 201),
    ('primary', '#abc'), ('primary', 'red'), ('secondary', '#GGGGGG'),
    ('stamps', '0'), ('stamps', '-2'), ('stamps', '1.5'), ('stamps', '101'),
    ('stamps', True), ('stamps', '999999999999'), ('email', 'bad@'),
    ('email', 'x' * 255), ('customer', ['invalid'])])
def test_invalid(card, key, value):
    card[key] = value
    with pytest.raises(ValidationError):
        validate(card)


def test_identifiers_stable_class_unique_people(card):
    card = validate(card)
    config = Config({})
    first, second = identifiers(card, config), identifiers(card, config)
    assert first['class_id'] == second['class_id']
    assert first['merchant_id'] == second['merchant_id']
    assert first['object_id'] != second['object_id']
    assert first['customer_id'] != second['customer_id']
    UUID(first['customer_id'])
    card['customer'] = 'Otra persona'
    card['email'] = 'otro@example.com'
    assert identifiers(card, config)['class_id'] == first['class_id']
    card['reward'] = 'Otra recompensa'
    assert identifiers(card, config)['class_id'] != first['class_id']
    assert re.fullmatch(r'demo\.[A-Za-z0-9_.-]+', first['class_id'])


def test_qr_is_generated_locally():
    assert qr_data('opaque-uuid').startswith('data:image/png;base64,iVBOR')


def client_with_csrf():
    client = create_app(Config({})).test_client()
    response = client.get('/')
    assert response.status_code == 200
    return client, form_tokens(client, response)


def test_demo_no_wallet_call(card, monkeypatch):
    def forbidden(*args):
        raise AssertionError('DEMO must not contact Google')
    monkeypatch.setattr('app.GoogleWallet.prepare', forbidden)
    client, token = client_with_csrf()
    result = client.post('/cards', data={**card, **token, 'customer_id': 'attacker'})
    assert result.status_code == 200
    text = result.get_data(as_text=True)
    assert 'DEMO preparada' in text and 'No se ha emitido' in text
    assert 'https://pay.google.com/gp/v/save/' not in text
    assert 'attacker' not in text
    assert result.headers['Cache-Control'] == 'no-store'


def test_csrf_required(card):
    assert create_app(Config({})).test_client().post('/cards', data=card).status_code == 400


def test_invalid_form_route(card):
    client, token = client_with_csrf()
    assert client.post('/cards', data={**card, 'stamps': '0', **token}).status_code == 400


def test_html_is_escaped(card):
    client, token = client_with_csrf()
    text = client.post('/cards', data={**card, 'business': '<script>alert(1)</script>',
                                     **token}).get_data(as_text=True)
    assert '<script>alert(1)</script>' not in text
    assert '&lt;script&gt;' in text


def test_oversize():
    assert create_app(Config({})).test_client().post('/cards', data={'x': 'a' * 20000}).status_code == 413


def test_replay_preserves_ids(card):
    client, tokens = client_with_csrf()
    first = client.post('/cards', data={**card, **tokens}).get_data(as_text=True)
    second = client.post('/cards', data={**card, **tokens}).get_data(as_text=True)
    for key in ('customer_id', 'object_id'):
        pattern = rf'<dt>{key}</dt><dd>([^<]+)</dd>'
        assert re.search(pattern, first).group(1) == re.search(pattern, second).group(1)


@pytest.mark.parametrize('issuance', ['', 'tampered-identifier'])
def test_unsigned_identifiers_rejected(card, issuance):
    client, tokens = client_with_csrf()
    response = client.post('/cards', data={**card, **tokens, 'issuance': issuance})
    assert response.status_code == 400
    assert 'caducado' in response.get_data(as_text=True)


def test_token_bound_to_session(card):
    first, tokens = client_with_csrf()
    second, second_tokens = client_with_csrf()
    response = second.post('/cards', data={**card, **second_tokens, 'issuance': tokens['issuance']})
    assert response.status_code == 400


def test_non_ascii_csrf_is_safe(card):
    client, tokens = client_with_csrf()
    assert client.post('/cards', data={**card, **tokens, 'csrf': 'á'}).status_code == 400


def test_tabs_have_independent_ids(card):
    client, first = client_with_csrf()
    second = form_tokens(client)
    a = client.post('/cards', data={**card, **first}).get_data(as_text=True)
    b = client.post('/cards', data={**card, **second}).get_data(as_text=True)
    pattern = r'<dt>object_id</dt><dd>([^<]+)</dd>'
    assert re.search(pattern, a).group(1) != re.search(pattern, b).group(1)


def test_expired_form(card, monkeypatch):
    from itsdangerous import TimestampSigner
    monkeypatch.setattr(TimestampSigner, 'get_timestamp', lambda self: 1000)
    client, tokens = client_with_csrf()
    monkeypatch.setattr(TimestampSigner, 'get_timestamp', lambda self: 5001)
    response = client.post('/cards', data={**card, **tokens})
    assert response.status_code == 400
    assert 'caducado' in response.get_data(as_text=True)
