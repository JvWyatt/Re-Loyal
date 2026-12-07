import jwt
import pytest
from cryptography.hazmat.primitives import serialization
from google.auth.exceptions import RefreshError
from requests.exceptions import ConnectionError

from config import Config
from services.card_service import identifiers, validate
from services.google_wallet import GoogleWallet, WalletError, payloads
from services.jwt_service import save_link
from tests.helpers import gol_dorado_image_env, mock_session, response


def test_payload_schema_and_ids(card, real_config):
    card = validate(card)
    ids = identifiers(card, real_config)
    cls, obj = payloads(card, ids, real_config)
    assert cls['reviewStatus'] == 'UNDER_REVIEW'
    assert cls['programLogo']['sourceUri']['uri'].startswith('https://')
    assert obj['classId'] == cls['id']
    assert obj['barcode'] == {'type': 'QR_CODE', 'value': ids['customer_id']}
    assert obj['state'] == 'ACTIVE' and obj['accountName'] == card['customer']
    assert 'email' not in obj
    assert ids['object_id'].startswith(real_config.issuer + '.')


def test_rs256_verified(account):
    link = save_link(account, '123.object', ['http://127.0.0.1:5000'])
    token = link.removeprefix('https://pay.google.com/gp/v/save/')
    private = serialization.load_pem_private_key(account['private_key'].encode(), password=None)
    decoded = jwt.decode(token, private.public_key(), algorithms=['RS256'], audience='google')
    assert decoded['typ'] == 'savetowallet'
    assert decoded['payload'] == {'loyaltyObjects': [{'id': '123.object'}]}
    assert decoded['iss'] == account['client_email']
    assert len(link) < 1800
    assert 'private_key' not in str(decoded)


@pytest.mark.parametrize('statuses,expected_methods', [
    ([404, 404, 200, 200], ['GET', 'GET', 'POST', 'POST']),
    ([404, 200, 200], ['GET', 'GET', 'POST']),
    ([404, 404, 409, 200, 200], ['GET', 'GET', 'POST', 'GET', 'POST'])])
def test_create_reuse_and_race(card, real_config, monkeypatch, statuses, expected_methods):
    session = mock_session(monkeypatch, statuses)
    card = validate(card)
    link = GoogleWallet(real_config).prepare(card, identifiers(card, real_config))
    assert link.startswith('https://pay.google.com/gp/v/save/')
    assert [c.args[0] for c in session.request.call_args_list] == expected_methods
    assert all(c.kwargs['timeout'] == 20 for c in session.request.call_args_list)


@pytest.mark.parametrize('status,message', [(401, 'autenticación'), (403, 'no autorizada'),
                                           (400, 'LoyaltyClass'), (503, 'LoyaltyClass')])
def test_api_errors(card, real_config, monkeypatch, status, message):
    mock_session(monkeypatch, [404, status])
    card = validate(card)
    with pytest.raises(WalletError, match=message):
        GoogleWallet(real_config).prepare(card, identifiers(card, real_config))


def test_duplicate_object(card, real_config, monkeypatch):
    mock_session(monkeypatch, [200], object_data={'accountName': 'Otra persona'})
    card = validate(card)
    with pytest.raises(WalletError, match='duplicado'):
        GoogleWallet(real_config).prepare(card, identifiers(card, real_config))


@pytest.mark.parametrize('failure,message', [(ConnectionError('secret-token'), 'conectar'),
                                           (RefreshError('secret-token'), 'OAuth')])
def test_transport_errors(card, real_config, monkeypatch, failure, message):
    session = mock_session(monkeypatch, [])
    session.request.side_effect = failure
    card = validate(card)
    with pytest.raises(WalletError, match=message) as error:
        GoogleWallet(real_config).prepare(card, identifiers(card, real_config))
    assert 'secret-token' not in str(error.value)


def test_sign_failure(card, real_config, monkeypatch):
    session = mock_session(monkeypatch, [])
    def bad_sign(*args):
        raise ValueError('private-secret')
    monkeypatch.setattr('services.google_wallet.save_link', bad_sign)
    card = validate(card)
    with pytest.raises(WalletError, match='firmar'):
        GoogleWallet(real_config).prepare(card, identifiers(card, real_config))
    session.request.assert_not_called()


def test_missing_config(card):
    with pytest.raises(WalletError, match='no disponible'):
        GoogleWallet(Config({})).prepare(card, {})


def test_corrupt_credentials(card, real_config):
    real_config.credentials_file.write_text('not json')
    card = validate(card)
    with pytest.raises(WalletError, match='cargar las credenciales'):
        GoogleWallet(real_config).prepare(card, identifiers(card, real_config))


def test_concurrent_object_insert(card, real_config, monkeypatch):
    card = validate(card)
    ids = identifiers(card, real_config)
    _, obj = payloads(card, ids, real_config)
    mock_session(monkeypatch, [404, 200, 409, 200], object_data=obj)
    assert GoogleWallet(real_config).prepare(card, ids).startswith('https://pay.google.com/gp/v/save/')


@pytest.mark.parametrize('status', ['DRAFT', 'UNDER_REVIEW', 'REJECTED', ''])
def test_class_not_approved_stops_object_creation(card, real_config, monkeypatch, status):
    session = mock_session(monkeypatch, [404, 200], class_status=status)
    card = validate(card)
    with pytest.raises(WalletError, match='publicación'):
        GoogleWallet(real_config).prepare(card, identifiers(card, real_config))
    assert all(c.args[0] == 'GET' for c in session.request.call_args_list)


@pytest.mark.parametrize('document', ['[]', '{}', '{"type":"authorized_user"}', 'null'])
def test_invalid_credential_structure(card, real_config, document):
    real_config.credentials_file.write_text(document)
    with pytest.raises(WalletError, match='credenciales'):
        GoogleWallet(real_config).load_credentials()


def test_check_access_demo_no_logo(real_config, monkeypatch):
    real_config.mode = 'demo'
    real_config.logo = ''
    session = mock_session(monkeypatch, [200])
    assert GoogleWallet(real_config).check_access()
    call = session.request.call_args
    assert call.args[0] == 'GET'
    assert f'issuerId={real_config.issuer}&maxResults=1' in call.args[1]
    assert 'json' not in call.kwargs


def test_bad_google_response(card, real_config, monkeypatch):
    session = mock_session(monkeypatch, [])
    result = response(200)
    result.json.side_effect = ValueError('secret-token')
    session.request.side_effect = [result]
    card = validate(card)
    with pytest.raises(WalletError, match='respuesta inválida') as error:
        GoogleWallet(real_config).prepare(card, identifiers(card, real_config))
    assert 'secret-token' not in str(error.value)


def test_rate_limit(real_config, monkeypatch):
    mock_session(monkeypatch, [429])
    with pytest.raises(WalletError, match='limitó'):
        GoogleWallet(real_config).check_access()


def test_jwt_length_guard(account):
    with pytest.raises(ValueError, match='largo'):
        save_link(account, '123.object', ['https://' + 'x' * 2000])


def test_credentials_only_load_locally(real_config, monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError('Cargar el JSON no debe llamar a Google')
    monkeypatch.setattr('services.google_wallet.AuthorizedSession', forbidden)
    account, credentials = GoogleWallet(real_config).load_credentials()
    assert credentials.service_account_email == account['client_email']
    assert not credentials.valid


def test_missing_credentials_file(real_config):
    real_config.credentials_file = real_config.credentials_file.parent / 'missing.json'
    with pytest.raises(WalletError, match='credenciales') as error:
        GoogleWallet(real_config).load_credentials()
    assert str(real_config.credentials_file) not in str(error.value)


def test_object_creation_rejected(card, real_config, monkeypatch):
    mock_session(monkeypatch, [404, 200, 400])
    card = validate(card)
    with pytest.raises(WalletError, match='LoyaltyObject'):
        GoogleWallet(real_config).prepare(card, identifiers(card, real_config))


def test_get_has_no_json_body(real_config, monkeypatch):
    session = mock_session(monkeypatch, [200])
    GoogleWallet(real_config).check_access()
    assert 'json' not in session.request.call_args.kwargs


def test_gol_dorado_logo_payload_without_native_stamps(card, real_config):
    import json
    values = gol_dorado_image_env()
    config = Config({**values, 'GOOGLE_WALLET_MODE': 'real',
                     'GOOGLE_WALLET_ISSUER_ID': real_config.issuer,
                     'GOOGLE_WALLET_SERVICE_ACCOUNT_FILE': str(real_config.credentials_file)})
    card = validate({**card, 'business': 'Gol Dorado'})
    ids = identifiers(card, config)
    cls, obj = payloads(card, ids, config)
    assert cls['programLogo']['sourceUri']['uri'] == values['GOOGLE_WALLET_LOGO_URL']
    assert cls['programName'] == 'Gol Dorado'
    assert obj['classId'] == cls['id']
    serialized = json.dumps([cls, obj])
    for url in config.stamp_images.values():
        assert url not in serialized  # Sin inventar propiedades o una cuadrícula nativa.


def test_auxiliary_stamp_images_do_not_change_class_id(card):
    config = Config(gol_dorado_image_env())
    card = validate(card)
    before = identifiers(card, config)['class_id']
    config.stamp_images = {'empty': '', 'normal': '', 'final': ''}
    assert identifiers(card, config)['class_id'] == before
