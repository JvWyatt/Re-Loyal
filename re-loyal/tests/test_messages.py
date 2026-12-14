"""Mensajes nativos de Google Wallet (`AddMessage` + `TEXT_AND_NOTIFY`): contrato, límites y errores."""
import copy
import time

import pytest

from domain.program import PlatformError
from services.google_wallet import WalletError
from services.messaging import Messaging
from tests.test_platform import login, post
from tests.test_wallet_platform import setup, transport  # noqa: F401


def saved(store, sync, bid, cid, transport):
    """Tarjeta emitida y guardada por el cliente (Google confirma hasUsers)."""
    assert sync.sync(bid, cid)
    oid = store.card(bid, cid)['object_id']
    transport.resources['loyaltyObject/' + oid]['hasUsers'] = True
    with store.repo.transaction() as db:
        db.execute('UPDATE cards SET has_users=1 WHERE id=?', (cid,))
    return oid


def posts(transport):
    return [(r, b['message']) for m, r, b in transport.calls if m == 'POST' and r.endswith('/addMessage')]


def recipients(store, draft):
    with store.repo.read() as db:
        return [dict(r) for r in db.execute('SELECT * FROM message_recipients WHERE draft_id=? ORDER BY rowid', (draft,))]


def test_individual_message_uses_native_addmessage_and_does_not_touch_card_fields(setup, transport):
    store, sync, bid, cid, aid = setup
    oid = saved(store, sync, bid, cid, transport)
    before = copy.deepcopy(transport.resources['loyaltyObject/' + oid])
    class_before = copy.deepcopy(transport.resources[next(k for k in transport.resources if k.startswith('loyaltyClass/'))])
    calls = len(transport.calls)
    draft = Messaging(store).send(bid, aid, 'Tu sello te espera', 'Pasa hoy y suma un sello.', [cid])
    (resource, message), = posts(transport)
    assert resource == f'loyaltyObject/{oid}/addMessage'                       # por pase, nunca por clase
    assert message['messageType'] == 'TEXT_AND_NOTIFY'
    assert (message['header'], message['body']) == ('Tu sello te espera', 'Pasa hoy y suma un sello.')
    (row,) = recipients(store, draft)
    assert (row['status'], row['notify'], row['error']) == ('accepted', 1, None)
    after = transport.resources['loyaltyObject/' + oid]
    assert after['messages'][0]['id'] == row['message_id']
    # Los campos de la tarjeta (módulos de texto, saldo, título) siguen exactamente igual.
    for key in ('textModulesData', 'loyaltyPoints', 'accountName', 'barcode'):
        assert after.get(key) == before.get(key)
    assert transport.resources[next(k for k in transport.resources if k.startswith('loyaltyClass/'))] == class_before
    assert not any(m == 'PATCH' for m, *_ in transport.calls[calls:])        # sin PATCH de descripción ni de campos


def test_collective_message_skips_unsaved_cards_and_keeps_history(setup, transport):
    store, sync, bid, cid, aid = setup
    saved(store, sync, bid, cid, transport)
    other, _ = store.enroll(bid, {'name': 'Beto', 'phone': '555000111', 'consent': 'yes', 'birth_date': '1990-05-17'})
    msg = Messaging(store)
    draft = msg.send_segment(bid, aid, 'all', None, 'Novedad', 'Esta semana 2x1.', [cid, other])
    rows = {r['card_id']: r for r in recipients(store, draft)}
    assert rows[cid]['status'] == 'accepted' and rows[other]['status'] == 'skipped'
    assert 'no está guardada' in rows[other]['error']
    assert len(posts(transport)) == 1
    detail, listed, counts = msg.draft(bid, draft)
    assert (counts['accepted'], counts['skipped'], counts['notified']) == (1, 1, 1)
    assert msg.history(bid)[0]['accepted'] == 1 and msg.for_customer(bid, cid)[0]['header'] == 'Novedad'
    with pytest.raises(PlatformError, match='guardada'):
        msg.send(bid, aid, 'Solo Beto', 'Hola', [other])       # nadie alcanzable: no se crea nada
    assert msg.count(bid) == 1


def test_fourth_notification_in_24h_is_sent_silently(setup, transport):
    store, sync, bid, cid, aid = setup
    saved(store, sync, bid, cid, transport)
    msg = Messaging(store)
    drafts = [msg.send(bid, aid, f'Aviso {i}', f'Mensaje {i}', [cid]) for i in range(4)]
    kinds = [m['messageType'] for _, m in posts(transport)]
    assert kinds == ['TEXT_AND_NOTIFY'] * 3 + ['TEXT']
    last = recipients(store, drafts[-1])[0]
    assert (last['status'], last['notify']) == ('accepted', 0)
    review = msg.preview(bid, [cid])
    assert (review['notice'], review['silent']) == (0, 1)


def test_google_quota_exception_falls_back_to_text(setup, transport, monkeypatch):
    store, sync, bid, cid, aid = setup
    saved(store, sync, bid, cid, transport)
    original = transport.request

    def quota(method, url, **kwargs):
        if url.endswith('/addMessage') and kwargs['json']['message']['messageType'] == 'TEXT_AND_NOTIFY':
            transport.calls.append((method, url.split('/v1/')[1], kwargs['json']))
            class Reply:
                status_code = 429
                def json(self): return {'error': {'message': 'QuotaExceededException'}}
            return Reply()
        return original(method, url, **kwargs)
    monkeypatch.setattr(transport, 'request', quota)
    draft = Messaging(store).send(bid, aid, 'Aviso', 'Mensaje', [cid])
    (row,) = recipients(store, draft)
    assert (row['status'], row['notify']) == ('accepted', 0) and 'Sin aviso' in row['error']
    sent = [m['messageType'] for _, m in posts(transport)]
    assert sent == ['TEXT_AND_NOTIFY', 'TEXT']


def test_unsaved_pass_fails_then_retry_uses_a_new_message(setup, transport):
    store, sync, bid, cid, aid = setup
    oid = saved(store, sync, bid, cid, transport)
    transport.resources['loyaltyObject/' + oid]['hasUsers'] = False        # el cliente borró la tarjeta
    msg = Messaging(store)
    draft = msg.send(bid, aid, 'Hola', 'Mensaje', [cid])
    (row,) = recipients(store, draft)
    assert row['status'] == 'failed' and 'no está guardado' in row['error'] and not posts(transport)
    transport.resources['loyaltyObject/' + oid]['hasUsers'] = True
    msg.retry(bid, aid, row['id'])
    (again,) = recipients(store, draft)
    assert again['status'] == 'accepted' and again['message_id'] != row['message_id'] and len(posts(transport)) == 1
    with pytest.raises(PlatformError):
        msg.retry(bid, aid, again['id'])       # solo los fallidos se reintentan


def test_lost_response_is_checked_with_get_and_never_resent(setup, transport, monkeypatch):
    store, sync, bid, cid, aid = setup
    saved(store, sync, bid, cid, transport)
    original = transport.request

    def lost(method, url, **kwargs):
        result = original(method, url, **kwargs)
        if url.endswith('/addMessage'):
            raise WalletError('Respuesta perdida')       # Google lo aplicó, pero no lo supimos
        return result
    monkeypatch.setattr(transport, 'request', lost)
    msg = Messaging(store)
    draft = msg.send(bid, aid, 'Hola', 'Mensaje', [cid])
    (row,) = recipients(store, draft)
    assert row['status'] == 'unknown' and len(posts(transport)) == 1
    monkeypatch.setattr(transport, 'request', original)
    msg.reconcile(bid, aid, row['id'])
    (row,) = recipients(store, draft)
    assert row['status'] == 'accepted' and len(posts(transport)) == 1           # no hubo segundo POST


def test_absent_message_after_ten_minutes_becomes_failed_not_resent(setup, transport, monkeypatch):
    store, sync, bid, cid, aid = setup
    oid = saved(store, sync, bid, cid, transport)
    original = transport.request
    monkeypatch.setattr(transport, 'request', lambda m, u, **k: (_ for _ in ()).throw(WalletError('x'))
                        if u.endswith('/addMessage') else original(m, u, **k))
    msg = Messaging(store)
    draft = msg.send(bid, aid, 'Hola', 'Mensaje', [cid])
    (row,) = recipients(store, draft)
    assert row['status'] == 'unknown'
    monkeypatch.setattr(transport, 'request', original)
    transport.resources['loyaltyObject/' + oid]['messages'] = []
    msg.reconcile(bid, aid, row['id'])
    assert recipients(store, draft)[0]['status'] == 'unknown'                  # aún puede estar en vuelo
    with store.repo.transaction() as db:
        db.execute('UPDATE message_recipients SET attempted_at=?', (int(time.time()) - 700,))
    msg.reconcile(bid, aid, row['id'])
    assert recipients(store, draft)[0]['status'] == 'failed'


def test_ten_message_limit_only_frees_our_own_oldest_message(setup, transport):
    store, sync, bid, cid, aid = setup
    oid = saved(store, sync, bid, cid, transport)
    foreign = [{'id': f'otro-{i}', 'header': 'Ajeno', 'body': str(i)} for i in range(10)]
    transport.resources['loyaltyObject/' + oid]['messages'] = copy.deepcopy(foreign)
    msg = Messaging(store)
    draft = msg.send(bid, aid, 'Hola', 'Mensaje', [cid])
    (row,) = recipients(store, draft)
    assert row['status'] == 'failed' and 'diez mensajes' in row['error']
    assert transport.resources['loyaltyObject/' + oid]['messages'] == foreign   # no se borró nada ajeno
    transport.resources['loyaltyObject/' + oid]['messages'] = []
    first = msg.send(bid, aid, 'Primero', 'Uno', [cid])
    own = recipients(store, first)[0]
    transport.resources['loyaltyObject/' + oid]['messages'] += [dict(m) for m in foreign[:8]]
    assert len(transport.resources['loyaltyObject/' + oid]['messages']) == 9
    transport.resources['loyaltyObject/' + oid]['messages'].append({'id': 'otro-9', 'header': 'A', 'body': 'B'})
    msg.send(bid, aid, 'Segundo', 'Dos', [cid])
    ids = [m['id'] for m in transport.resources['loyaltyObject/' + oid]['messages']]
    assert own['message_id'] not in ids and len(ids) == 10 and 'otro-9' in ids


def test_message_validation_rejects_links_and_long_text(setup, transport):
    store, sync, bid, cid, aid = setup
    saved(store, sync, bid, cid, transport)
    msg = Messaging(store)
    for header, body in (('Hola', 'Mira https://ejemplo.test'), ('<b>x</b>', 'Hola'), ('A' * 29, 'Hola'),
                         ('Hola', 'x' * 161), ('', 'Hola')):
        with pytest.raises(PlatformError):
            msg.send(bid, aid, header, body, [cid])
    assert not posts(transport)


def test_demo_mode_never_sends(tmp_path):
    from config import Config
    from services.platform_service import PlatformService
    store = PlatformService(tmp_path / 'p.db', Config({'SECRET_KEY': 'x' * 40, 'GOOGLE_WALLET_MODE': 'demo'}))
    store.seed()
    with pytest.raises(PlatformError, match='Wallet real'):
        Messaging(store).send('b', 'a', 'Hola', 'Mensaje', ['c'])


def test_message_pages_flow_isolation_and_idempotent_token(setup, transport, tmp_path):
    store, sync, bid, cid, aid = setup
    saved(store, sync, bid, cid, transport)
    from app import create_app
    app = create_app(store.config, database_path=store.repo.path)
    app.testing = True
    owner = app.test_client()
    login(owner)
    page = owner.get('/business/messages?segment=all').data.decode()
    assert 'Alex' in page and 'name="notify"' in page and 'data-send disabled' not in page
    review = post(owner, '/business/messages/review', {'segment': 'all', 'header': 'Hola', 'body': 'Mensaje',
                                                       'notify': 'yes', 'cards': [cid]})
    html = review.data.decode()
    assert review.status_code == 200 and 'Confirmar y enviar' in html and '1</strong> con notificación' in html
    assert not posts(transport)                                              # revisar no envía
    token = html.split('name="token" value="')[1].split('"')[0]
    form = {'segment': 'all', 'header': 'Hola', 'body': 'Mensaje', 'notify': 'yes', 'cards': [cid], 'token': token}
    first = post(owner, '/business/messages/send', form)
    second = post(owner, '/business/messages/send', form)                    # doble clic
    assert first.status_code == second.status_code == 303 and first.headers['Location'] == second.headers['Location']
    assert len(posts(transport)) == 1
    detail = owner.get(first.headers['Location']).data.decode()
    assert 'Entregado a Wallet' in detail and 'con aviso' in detail
    assert 'Hola' in owner.get('/business/messages').data.decode()
    # Otro comercio no ve ni opera sobre este mensaje.
    other = store.create_business('Café', 'cafe', 'cafe@reloyal.test', 'Cafe-Prueba-2026!')
    stranger = app.test_client()
    stranger.get('/login')
    assert post(stranger, '/login', {'email': 'cafe@reloyal.test', 'password': 'Cafe-Prueba-2026!'}).status_code == 303
    assert stranger.get(first.headers['Location']).status_code == 400
    assert other


def test_customer_page_sends_an_individual_message(setup, transport):
    store, sync, bid, cid, aid = setup
    saved(store, sync, bid, cid, transport)
    from app import create_app
    app = create_app(store.config, database_path=store.repo.path)
    app.testing = True
    owner = app.test_client()
    login(owner)
    assert 'Enviar mensaje' in owner.get(f'/business/customers/{cid}').data.decode()
    response = post(owner, f'/business/customers/{cid}/message', {'header': 'Hola Alex', 'body': 'Te esperamos.', 'notify': 'yes'})
    assert response.status_code == 303
    (_, message), = posts(transport)
    assert message['header'] == 'Hola Alex' and message['messageType'] == 'TEXT_AND_NOTIFY'
    assert 'Hola Alex' in owner.get(f'/business/customers/{cid}').data.decode()
