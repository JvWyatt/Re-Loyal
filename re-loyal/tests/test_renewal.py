"""Renovación de programas, vigencia y detalles mínimos de la tarjeta."""
from datetime import date, timedelta

import pytest

from domain.program import PlatformError, card_modules, class_modules, validate_program
from services.messaging import Messaging
from services.renewal import Renewals
from tests.helpers import add_stamps
from tests.test_messages import posts, recipients, saved
from tests.test_platform import login, post
from tests.test_wallet_platform import setup, transport  # noqa: F401

FUTURE = (date.today() + timedelta(days=90)).isoformat()
NEW = {'reward': 'Café gratis', 'conditions': 'Doble sello los martes.', 'goal': '5', 'valid_until': FUTURE}


@pytest.fixture
def world(setup, transport):
    """Alex (guardada, 3 sellos), Beto (premio sin canjear) y Carla (sin pase en Wallet)."""
    store, sync, bid, alex, aid = setup
    saved(store, sync, bid, alex, transport)
    beto, _ = store.enroll(bid, {'name': 'Beto', 'phone': '555000111', 'consent': 'yes', 'birth_date': '1990-05-17'})
    carla, _ = store.enroll(bid, {'name': 'Carla', 'phone': '555000222', 'consent': 'yes', 'birth_date': '1990-05-17'})
    add_stamps(store, bid, alex, aid, 3)
    add_stamps(store, bid, beto, aid, store.card(bid, beto)['goal'])
    assert sync.sync(bid, beto) and sync.sync(bid, alex)
    return store, sync, bid, aid, alex, beto, carla


def test_review_lists_changes_and_affected_clients(world):
    store, _, bid, aid, alex, beto, carla = world
    review = Renewals(store).review(bid, NEW)
    labels = [c[0] for c in review['changes']]
    assert labels == ['Premio', 'Promoción', 'Sellos para el premio', 'Vigencia']
    impact = review['impact']
    assert (impact['total'], impact['with_progress'], impact['rewards_kept']) == (3, 2, 1)
    assert {c['name'] for c in impact['clients']} == {'Alex', 'Beto'}
    for bad in ({**NEW, 'goal': '0'}, {**NEW, 'goal': 'x'}, {**NEW, 'reward': ''}, {**NEW, 'reward': 'R' * 21},
                {**NEW, 'valid_until': '2001-01-01'}, {**NEW, 'valid_until': 'mañana'}):
        with pytest.raises(PlatformError):
            Renewals(store).review(bid, bad)


def test_renewal_resets_everyone_keeps_clients_history_and_pending_rewards(world, transport):
    store, sync, bid, aid, alex, beto, carla = world
    old_terms = store.card(bid, alex)['terms_id']
    movements = len(store.history(bid, alex)), len(store.history(bid, beto))
    object_id = store.card(bid, alex)['object_id']
    result = Renewals(store).apply(bid, aid, NEW, 'renovacion-1')
    assert result['applied'] and result['impact']['with_progress'] == 2
    cards = {c['id']: store.card(bid, c['id']) for c in store.cards(bid)}
    assert len(cards) == 3                                                     # los clientes se conservan
    for cid, card in cards.items():
        # Quien ya tenía progreso o premio abre un ciclo nuevo; una tarjeta vacía solo adopta las condiciones nuevas.
        assert (card['stamps'], card['redeemed'], card['cycle'], card['goal']) == (0, 0, 1 if cid == carla else 2, 5)
        assert card['terms_id'] != old_terms
    assert (len(store.history(bid, alex)), len(store.history(bid, beto))) == movements   # historial intacto
    # El premio ya ganado por Beto sigue pendiente, con las condiciones del programa anterior, y se puede entregar.
    (reward,) = [r for r in store.earned_rewards(bid, beto) if r['status'] == 'pending']
    assert reward['cycle'] == 1
    store.movement(bid, beto, 'redeem', aid, reward_cycle=1, operation_key='canje-viejo')
    assert [r['status'] for r in store.earned_rewards(bid, beto)] == ['redeemed']
    assert store.card(bid, beto)['stamps'] == 0 and store.card(bid, beto)['cycle'] == 2
    archived = store.loyalty()
    with store.repo.read() as db:
        assert db.execute('SELECT COUNT(*) FROM card_archive WHERE card_id=?', (alex,)).fetchone()[0] == 1
        renewal = dict(db.execute('SELECT * FROM program_renewals').fetchone())
        assert (renewal['affected'], renewal['with_progress'], renewal['rewards_kept']) == (3, 2, 1)
        assert db.execute("SELECT policy FROM loyalty_transitions").fetchone()[0] == 'reset'
    assert archived
    # Wallet: mismo objeto, misma clase; sin que el cliente vuelva a descargarla.
    sync.request_refresh(bid)
    after = store.card(bid, alex)
    assert after['object_id'] == object_id and after['wallet_state'] == 'ready'
    body = transport.resources['loyaltyObject/' + object_id]
    assert body['loyaltyPoints']['balance']['string'] == '0/5'
    assert body['validTimeInterval'] == {'end': {'date': FUTURE + 'T23:59:59'}}
    klass = transport.resources[next(k for k in transport.resources if k.startswith('loyaltyClass/'))]
    assert klass['programName'] == 'Café gratis'
    assert Renewals(store).history(bid)[0]['previous']['goal'] != 5


def test_renewal_is_applied_once_and_requires_explicit_confirmation(world):
    store, _, bid, aid, alex, beto, carla = world
    from app import create_app
    app = create_app(store.config, database_path=store.repo.path)
    app.testing = True
    owner = app.test_client()
    login(owner)
    review = post(owner, '/business/program/renew', NEW)
    html = review.data.decode()
    assert review.status_code == 200 and 'Premio' in html and 'Café gratis' in html and 'Beto' in html
    assert 'Entiendo que se reiniciarán los sellos de 2 cliente(s)' in html
    token = html.split('name="token" value="')[1].split('"')[0]
    refused = post(owner, '/business/program/renew/apply', {**NEW, 'token': token})
    assert refused.status_code == 400 and store.card(bid, alex)['stamps'] == 3      # sin confirmar no pasa nada
    ok = post(owner, '/business/program/renew/apply', {**NEW, 'token': token, 'confirm': 'yes'})
    again = post(owner, '/business/program/renew/apply', {**NEW, 'token': token, 'confirm': 'yes'})
    assert ok.status_code == again.status_code == 303
    assert store.card(bid, alex)['cycle'] == 2
    with store.repo.read() as db:
        assert db.execute('SELECT COUNT(*) FROM program_renewals').fetchone()[0] == 1
    page = owner.get('/business/program/renew').data.decode()
    assert 'Programas anteriores' in page and 'Renovado el' in page
    assert 'Nuevo programa' in owner.get('/business/program').data.decode()


def test_ordinary_edit_does_not_reset_progress(world):
    store, _, bid, aid, alex, beto, carla = world
    design = store.program(bid)
    design.update(goal=6, reward='Otro premio')
    store.save_program(bid, design)
    store.publish(bid)
    card = store.card(bid, alex)
    assert (card['stamps'], card['cycle'], card['goal']) == (3, 1, store.card(bid, alex)['goal']) and card['goal'] != 6
    with store.repo.read() as db:
        assert db.execute('SELECT COUNT(*) FROM program_renewals').fetchone()[0] == 0


def test_failed_wallet_updates_are_visible_and_retried(world, transport):
    store, sync, bid, aid, alex, beto, carla = world
    Renewals(store).apply(bid, aid, NEW, 'r-fail')
    transport.fail = True
    assert not sync.sync(bid, alex)
    status = Renewals(store).wallet_status(bid)
    assert status['pending'] >= 1 and status['failing'] >= 1
    transport.fail = False
    sync.request_refresh(bid)
    assert Renewals(store).wallet_status(bid) == {'pending': 0, 'failing': 0}
    assert store.card(bid, alex)['stamps'] == 0                      # el reinicio nunca se pierde por un fallo de Google


def test_renewal_announcement_uses_native_notification(world, transport):
    store, sync, bid, aid, alex, beto, carla = world
    result = Renewals(store).apply(bid, aid, {**NEW, 'announce': 'yes', 'header': '¡Nuevo programa!',
                                              'body': 'Café gratis con 5 sellos.'}, 'r-msg')
    assert result['message']
    sent = posts(transport)
    assert len(sent) == 1 and sent[0][1]['messageType'] == 'TEXT_AND_NOTIFY' and sent[0][1]['header'] == '¡Nuevo programa!'
    rows = {r['card_id']: r['status'] for r in recipients(store, result['message'])}
    assert rows[alex] == 'accepted' and rows[carla] == 'skipped'
    assert Messaging(store).history(bid)[0]['kind'] == 'renewal'
    with pytest.raises(PlatformError):
        Renewals(store).apply(bid, aid, {**NEW, 'announce': 'yes', 'header': '', 'body': ''}, 'r-bad')
    assert store.card(bid, alex)['cycle'] == 2 and not store.card(bid, alex)['redeemed']   # el mensaje inválido no aplicó nada


def test_expiry_blocks_new_stamps_and_enrollment_but_not_redeeming(world, transport):
    store, sync, bid, aid, alex, beto, carla = world
    yesterday = (date.today() - timedelta(days=1)).isoformat()
    design = store.program(bid)
    design['valid_until'] = yesterday
    store.save_program(bid, design)
    store.publish(bid)
    with pytest.raises(PlatformError, match='caducó'):
        store.movement(bid, alex, 'stamp', aid, operation_key='tarde')
    store.movement(bid, beto, 'redeem', aid, operation_key='canje-tras-caducar')      # los premios ganados se entregan
    with pytest.raises(PlatformError, match='ya terminó'):
        store.enroll(bid, {'name': 'Nuevo', 'phone': '999000111', 'consent': 'yes', 'birth_date': '1990-05-17'})
    assert Renewals(store).defaults(bid)['expired'] and Renewals(store).defaults(bid)['valid_until'] == ''


def test_expiry_is_optional_and_mapped_to_google_then_cleared(world, transport):
    store, sync, bid, aid, alex, beto, carla = world
    oid = store.card(bid, alex)['object_id']
    assert 'validTimeInterval' not in transport.resources['loyaltyObject/' + oid]       # indefinido por defecto
    design = store.program(bid)
    design['valid_until'] = FUTURE
    store.save_program(bid, design)
    store.publish(bid)
    sync.request_refresh(bid)
    assert transport.resources['loyaltyObject/' + oid]['validTimeInterval']['end']['date'].startswith(FUTURE)
    design['valid_until'] = ''
    store.save_program(bid, design)
    store.publish(bid)
    sync.request_refresh(bid)
    assert not transport.resources['loyaltyObject/' + oid].get('validTimeInterval')      # vuelve a ser indefinido
    with pytest.raises(PlatformError):
        validate_program({**store.program(bid), 'valid_until': '31-12-2030'})


def test_card_details_are_minimal_by_default(world, transport):
    store, sync, bid, aid, alex, beto, carla = world
    oid = store.card(bid, alex)['object_id']
    body = transport.resources['loyaltyObject/' + oid]
    klass = transport.resources[next(k for k in transport.resources if k.startswith('loyaltyClass/'))]
    assert body['textModulesData'] == [] and klass['textModulesData'] == [] and not body.get('linksModuleData')
    # Programas guardados con los módulos antiguos: el premio, el estado y los sellos restantes ya no se repiten.
    legacy = dict(store.program(bid), visible_fields=['reward', 'status', 'remaining', 'description', 'conditions'])
    card = store.card(bid, alex)
    assert [m['id'] for m in card_modules(legacy, card)] == ['conditions']
    assert class_modules(legacy) == []
    assert validate_program(legacy)['visible_fields'] == ['conditions']
