"""Un único mensaje temporal activo por tarjeta; la información permanente nunca se toca."""
import copy
import time
from datetime import date, timedelta

import pytest

from domain.program import PlatformError
from services.google_wallet import WalletError
from services.messaging import Messaging
from tests.test_messages import posts, recipients, saved
from tests.test_platform import login, post
from tests.test_wallet_platform import setup, transport  # noqa: F401


def permanent(obj):
    """Todo lo que no es el buzón de mensajes ni estado del titular: debe permanecer intacto."""
    return {k: copy.deepcopy(v) for k, v in obj.items() if k not in ('messages', 'hasUsers')}


def live(transport, oid):
    return [m['id'] for m in transport.resources['loyaltyObject/' + oid].get('messages', [])]


def message_patches(transport, since=0):
    return [b for m, r, b in transport.calls[since:] if m == 'PATCH' and r.startswith('loyaltyObject/')]


@pytest.fixture
def card(setup, transport):
    store, sync, bid, cid, aid = setup
    oid = saved(store, sync, bid, cid, transport)
    return store, sync, bid, cid, aid, oid


def test_new_message_replaces_only_the_previous_temporary_one(card, transport):
    store, sync, bid, cid, aid, oid = card
    foreign = {'id': 'mensaje-de-otro-sistema', 'header': 'Ajeno', 'body': 'Antiguo pero no es nuestro'}
    transport.resources['loyaltyObject/' + oid]['messages'] = [dict(foreign)]
    msg = Messaging(store)
    first = msg.send(bid, aid, 'Uno', 'Primer mensaje', [cid])
    (one,) = recipients(store, first)
    assert live(transport, oid) == ['mensaje-de-otro-sistema', one['message_id']]
    second = msg.send(bid, aid, 'Dos', 'Segundo mensaje', [cid])
    (two,) = recipients(store, second)
    assert live(transport, oid) == ['mensaje-de-otro-sistema', two['message_id']]     # sustituye solo al propio anterior
    assert transport.resources['loyaltyObject/' + oid]['messages'][0] == foreign     # el ajeno, intacto aunque sea más antiguo
    one, two = recipients(store, first)[0], recipients(store, second)[0]
    assert (one['active'], one['retired_reason'], one['status']) == (0, 'replaced', 'accepted')   # el historial se conserva
    assert (two['active'], two['retired_reason']) == (1, None)
    # Primero se añade el nuevo y después se retira el anterior (nunca queda la tarjeta sin mensaje).
    order = [(m, r.rsplit('/', 1)[-1]) for m, r, _ in transport.calls if r.startswith('loyaltyObject/') and (r.endswith('addMessage') or m == 'PATCH')]
    assert order.index(('POST', 'addMessage')) < len(order) - 1 and order[-1][0] == 'PATCH'


def test_legacy_messages_of_the_old_system_are_replaced_by_id_prefix(card, transport):
    store, sync, bid, cid, aid, oid = card
    transport.resources['loyaltyObject/' + oid]['messages'] = [
        {'id': 'reloyal-abc123', 'header': 'Antiguo', 'body': 'De la versión anterior'},
        {'id': 'externo', 'header': 'Otro', 'body': 'No es nuestro'}]
    Messaging(store).send(bid, aid, 'Nuevo', 'Mensaje', [cid])
    ids = live(transport, oid)
    assert 'reloyal-abc123' not in ids and 'externo' in ids and len(ids) == 2


def test_permanent_fields_survive_many_consecutive_sends_and_syncs(card, transport):
    store, sync, bid, cid, aid, oid = card
    design = store.program(bid)
    design.update(visible_fields=['conditions'], conditions='Un sello por visita. No acumulable.',
                  custom_fields=[{'label': 'Horario', 'value': 'De 9 a 18', 'type': 'text'}])
    store.save_program(bid, design)
    store.publish(bid)
    other, _ = store.enroll(bid, {'name': 'Beto', 'phone': '555000111', 'consent': 'yes', 'birth_date': '1990-05-17'})
    saved(store, sync, bid, other, transport)
    sync.request_refresh(bid)
    ooid = store.card(bid, other)['object_id']
    klass_key = next(k for k in transport.resources if k.startswith('loyaltyClass/'))
    snapshot = {key: permanent(transport.resources[key]) for key in ('loyaltyObject/' + oid, 'loyaltyObject/' + ooid, klass_key)}
    assert [m['body'] for m in snapshot['loyaltyObject/' + oid]['textModulesData']] == ['Un sello por visita. No acumulable.']
    msg = Messaging(store)
    start = len(transport.calls)
    for i in range(3):
        msg.send(bid, aid, f'Individual {i}', f'Texto {i}', [cid])                       # individual
        msg.send_segment(bid, aid, 'all', None, f'Colectivo {i}', f'Para todos {i}', [cid, other])   # colectivo
        sync.request_refresh(bid)                                                          # la sincronización normal no borra mensajes
    for key, before in snapshot.items():
        assert permanent(transport.resources[key]) == before, key                          # condiciones y campos intactos
    assert len(live(transport, oid)) == 1 and len(live(transport, ooid)) == 1               # uno activo por tarjeta
    assert transport.resources['loyaltyObject/' + oid]['messages'][0]['header'] == 'Colectivo 2'
    # Las peticiones de retirada/sustitución solo contienen `messages`.
    removals = [b for b in message_patches(transport, start) if 'messages' in b]
    assert removals and all(set(b) == {'messages'} for b in removals)
    with store.repo.read() as db:
        assert db.execute("SELECT COUNT(*) FROM message_recipients WHERE card_id=?", (cid,)).fetchone()[0] == 6   # historial completo
        assert db.execute("SELECT COUNT(*) FROM message_recipients WHERE card_id=? AND active=1", (cid,)).fetchone()[0] == 1


def test_expiry_retires_the_active_message_and_keeps_history(card, transport):
    store, sync, bid, cid, aid, oid = card
    msg = Messaging(store)
    before = permanent(transport.resources['loyaltyObject/' + oid])
    draft = msg.send(bid, aid, 'Oferta', 'Solo esta semana', [cid], expires_on=(date.today() + timedelta(days=3)).isoformat())
    (row,) = recipients(store, draft)
    assert row['active'] == 1 and row['expires_at'] > time.time() and msg.expire_due() == 0     # aún vigente
    with store.repo.transaction() as db:
        db.execute('UPDATE message_recipients SET expires_at=? WHERE id=?', (int(time.time()) - 5, row['id']))
    assert msg.expire_due() == 1
    (row,) = recipients(store, draft)
    assert (row['active'], row['retired_reason'], row['status']) == (0, 'expired', 'accepted')
    assert live(transport, oid) == [] and permanent(transport.resources['loyaltyObject/' + oid]) == before
    assert msg.expire_due() == 0                                                  # idempotente
    with pytest.raises(PlatformError, match='fecha futura|hoy'):
        msg.send(bid, aid, 'Tarde', 'Mensaje', [cid], expires_on=(date.today() - timedelta(days=1)).isoformat())
    with pytest.raises(PlatformError):
        msg.send(bid, aid, 'Mal', 'Mensaje', [cid], expires_on='31/12/2030')
    # Un mensaje en cola que caduca antes de enviarse no se envía.
    queued = msg.send(bid, aid, 'Otro', 'Mensaje', [cid])
    with store.repo.transaction() as db:
        db.execute("UPDATE message_recipients SET status='queued',active=0,expires_at=? WHERE draft_id=?", (int(time.time()) - 1, queued))
    msg.expire_due()
    assert recipients(store, queued)[0]['status'] == 'expired'


def test_manual_retire_individual_collective_and_failed_retire_is_retried(card, transport, monkeypatch):
    store, sync, bid, cid, aid, oid = card
    other, _ = store.enroll(bid, {'name': 'Beto', 'phone': '555000111', 'consent': 'yes', 'birth_date': '1990-05-17'})
    saved(store, sync, bid, other, transport)
    ooid = store.card(bid, other)['object_id']
    msg = Messaging(store)
    before = permanent(transport.resources['loyaltyObject/' + oid])
    draft = msg.send_segment(bid, aid, 'all', None, 'Hola', 'Mensaje', [cid, other])
    assert len(live(transport, oid)) == len(live(transport, ooid)) == 1
    row = [r for r in recipients(store, draft) if r['card_id'] == cid][0]
    assert msg.retire(bid, aid, recipient=row['id']) == 1                       # solo una tarjeta
    assert live(transport, oid) == [] and len(live(transport, ooid)) == 1
    with pytest.raises(PlatformError, match='ningún mensaje activo'):
        msg.retire(bid, aid, recipient=row['id'])
    # Retirada que falla: el mensaje sigue activo y pendiente de retirar, y se puede reintentar.
    original = transport.request
    monkeypatch.setattr(transport, 'request', lambda m, u, **k: (_ for _ in ()).throw(WalletError('Google caído'))
                        if m == 'PATCH' else original(m, u, **k))
    assert msg.retire(bid, aid, draft=draft) == 1
    pending = [r for r in recipients(store, draft) if r['card_id'] == other][0]
    assert (pending['active'], pending['retire_pending']) == (1, 1) and len(live(transport, ooid)) == 1
    monkeypatch.setattr(transport, 'request', original)
    assert msg.retire(bid, aid, card=other) == 1                                # «Reintentar retirada»
    final = [r for r in recipients(store, draft) if r['card_id'] == other][0]
    assert (final['active'], final['retire_pending'], final['retired_reason']) == (0, 0, 'manual')
    assert live(transport, ooid) == [] and permanent(transport.resources['loyaltyObject/' + oid]) == before
    assert msg.count(bid) == 1 and msg.history(bid)[0]['retired'] == 2


def test_late_reconciliation_never_displaces_a_newer_message(card, transport, monkeypatch):
    store, sync, bid, cid, aid, oid = card
    original = transport.request

    def lost(method, url, **kwargs):
        result = original(method, url, **kwargs)
        if url.endswith('/addMessage'):
            raise WalletError('Respuesta perdida')
        return result
    msg = Messaging(store)
    monkeypatch.setattr(transport, 'request', lost)
    old = msg.send(bid, aid, 'Viejo', 'Resultado incierto', [cid])
    monkeypatch.setattr(transport, 'request', original)
    (uncertain,) = recipients(store, old)
    assert uncertain['status'] == 'unknown' and not uncertain['active']
    new = msg.send(bid, aid, 'Nuevo', 'Este es el actual', [cid])
    assert len(live(transport, oid)) == 2                                          # el viejo sí llegó a Google
    msg.reconcile(bid, aid, uncertain['id'])
    (old_row,), (new_row,) = recipients(store, old), recipients(store, new)
    assert old_row['status'] == 'accepted' and old_row['active'] == 0 and old_row['retired_reason'] == 'replaced'
    assert new_row['active'] == 1
    assert live(transport, oid) == [new_row['message_id']]                         # solo queda el último


def test_pages_show_lifecycle_and_retire_buttons(card, transport):
    store, sync, bid, cid, aid, oid = card
    from app import create_app
    app = create_app(store.config, database_path=store.repo.path)
    app.testing = True
    owner = app.test_client()
    login(owner)
    page = owner.get('/business/messages').data.decode()
    assert 'name="expires_on"' in page and 'Mensaje temporal' in page and 'información permanente' in page
    review = post(owner, '/business/messages/review', {'segment': 'all', 'header': 'Hola', 'body': 'Texto', 'notify': 'yes',
                                                       'cards': [cid], 'expires_on': (date.today() + timedelta(days=2)).isoformat()})
    html = review.data.decode()
    assert 'Caduca el' in html and review.status_code == 200
    token = html.split('name="token" value="')[1].split('"')[0]
    form = {'segment': 'all', 'header': 'Hola', 'body': 'Texto', 'notify': 'yes', 'cards': [cid], 'token': token,
            'expires_on': (date.today() + timedelta(days=2)).isoformat()}
    location = post(owner, '/business/messages/send', form).headers['Location']
    detail = owner.get(location).data.decode()
    assert 'Activo en la tarjeta' in detail and 'Retirar de las tarjetas' in detail and 'Caduca el' in detail
    again = post(owner, '/business/messages/send', {**form, 'token': 'otro', 'header': 'Segundo'})
    assert 'Retirado: sustituido por un mensaje nuevo' in owner.get(location).data.decode()
    assert again.status_code == 303
    assert 'Activo ahora' in owner.get(f'/business/customers/{cid}').data.decode()
    assert post(owner, f'/business/customers/{cid}/message/retire').status_code == 303
    assert live(transport, oid) == []
    assert post(owner, f'/business/customers/{cid}/message/retire').status_code == 400    # nada activo
    assert 'Retirado: retirado a mano' in owner.get(again.headers['Location']).data.decode()
    assert post(owner, f'{location}/retire').status_code == 400
