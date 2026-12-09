"""Evolución del programa: condiciones inmutables, derechos ganados, avisos y editor.

Solo bases ficticias, claves efímeras y transporte simulado. Ninguna llamada real a Google.
"""
import base64
import io
import json
import os
import sqlite3
from datetime import datetime, timedelta, timezone

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec
from PIL import Image

from app import create_app
from config import Config
from domain.program import DEFAULT_VISIBLE, PlatformError, default_program
from repositories.migrations import CURRENT_VERSION, _upgrade, migrate
from services.loyalty_programs import LoyaltyPrograms
from services.push import PushCampaigns, ensure_vapid, readiness, subscription
from services.wallet_worker import WalletWorker
from tests.test_platform import actor, enroll, login, platform
from tests.test_wallet_platform import setup, transport


def valid_subscription():
    key = ec.generate_private_key(ec.SECP256R1())
    raw = key.public_key().public_bytes(serialization.Encoding.X962,
                                        serialization.PublicFormat.UncompressedPoint)
    return {'endpoint': 'https://fcm.googleapis.com/fcm/send/ficticio',
            'keys': {'p256dh': base64.urlsafe_b64encode(raw).rstrip(b'=').decode(),
                     'auth': base64.urlsafe_b64encode(os.urandom(16)).rstrip(b'=').decode()}}


def v5_database(path, published):
    """Base v5 con programa publicado, tarjetas con avance y un trabajo histórico."""
    with sqlite3.connect(path) as db:
        for target in range(1, 6):
            _upgrade(db, target)
        db.execute('PRAGMA user_version=5')
        db.execute("INSERT INTO businesses(id,name,slug,created_at) VALUES('b','Ficticio','ficticio','old')")
        db.execute("INSERT INTO users VALUES('u','u@example.test','original-hash','business','b')")
        db.execute('INSERT INTO programs(business_id,draft,published,revision,class_id) VALUES(?,?,?,?,?)',
                   ('b', json.dumps(published), json.dumps(published), 3, '123.original'))
        db.execute('''INSERT INTO cards(id,business_id,name,phone,recovery_hash,consent_at,goal,
            created_at,stamps,object_id,has_users,cycle) VALUES('c1','b','Uno','123456789','hash','old',7,'old',7,'123.c1',1,1)''')
        db.execute('''INSERT INTO cards(id,business_id,name,phone,recovery_hash,consent_at,goal,
            created_at,stamps,object_id,has_users,cycle,redeemed) VALUES('c2','b','Dos','987654321','hash','old',7,'old',7,'123.c2',1,2,1)''')
        db.execute('''INSERT INTO wallet_jobs(id,kind,business_id,card_id,dedupe_key,status,attempts,
            created_at,updated_at) VALUES('j1','message','b','c1','clave-unica','queued',2,'old','old')''')


def test_v6_migration_snapshots_terms_rewards_and_keeps_jobs(tmp_path):
    program = default_program()
    path = tmp_path / 'v5.sqlite3'
    v5_database(path, program)
    backups = migrate(path)
    assert len(backups) == 1
    with sqlite3.connect(path) as db:
        assert db.execute('PRAGMA user_version').fetchone()[0] == CURRENT_VERSION
        assert db.execute('PRAGMA foreign_key_check').fetchall() == []
        terms_id, source = db.execute('SELECT id,source FROM loyalty_terms').fetchone()
        assert source == 'legacy_snapshot'
        assert json.loads(db.execute('SELECT body FROM loyalty_terms WHERE id=?', (terms_id,)).fetchone()[0]) == program
        assert db.execute('SELECT terms_id FROM programs').fetchone()[0] == terms_id
        assert {r[0] for r in db.execute('SELECT terms_id FROM cards').fetchall()} == {terms_id}
        rewards = {r[0]: r[1] for r in db.execute('SELECT card_id,status FROM earned_rewards').fetchall()}
        assert rewards == {'c1': 'pending', 'c2': 'redeemed'}
        snapshot = json.loads(db.execute("SELECT terms FROM earned_rewards WHERE card_id='c1'").fetchone()[0])
        assert snapshot['goal'] == 7 and snapshot['reward'] == program['reward']
        # El trabajo histórico conserva ID, estado e intentos; no se adopta ni se reenvía.
        assert db.execute('SELECT id,status,attempts FROM wallet_jobs').fetchone() == ('j1', 'queued', 2)
        # El CHECK ampliado acepta los tipos nuevos sin tocar los existentes.
        db.execute('''INSERT INTO wallet_jobs(id,kind,business_id,dedupe_key,created_at,updated_at)
            VALUES('j2','push','b','push-clave','old','old')''')
        db.execute('''INSERT INTO wallet_jobs(id,kind,business_id,dedupe_key,created_at,updated_at)
            VALUES('j3','cleanup','b','cleanup-clave','old','old')''')
        assert db.execute("SELECT COUNT(*) FROM wallet_jobs WHERE kind IN ('push','cleanup')").fetchone()[0] == 2


def test_carry_transition_preserves_reward_rights_and_audits(platform):
    app, store, bid = platform
    store.publish(bid)
    first, _ = enroll(store, bid, number='541112345001', name='Uno')
    second, _ = enroll(store, bid, number='541112345002', name='Dos')
    loyalty = store.loyalty()
    with store.repo.transaction() as db:
        db.execute('UPDATE cards SET stamps=3 WHERE id=?', (first,))
        db.execute('UPDATE cards SET stamps=goal WHERE id=?', (second,))
        loyalty.reward(db, store._card(db, bid, second))
    old_terms = store.card(bid, first)['terms_id']
    draft = store.program(bid)
    draft.update(goal=5, reward='Premio nuevo')
    store.save_program(bid, draft)

    rows, fingerprint = loyalty.impacts(bid, 'carry')
    assert {row['id'] for row in rows} == {first, second}
    assert next(row for row in rows if row['id'] == second)['protected'] is True
    loyalty.transition(bid, actor(store, bid), 'carry', 'Promoción revisada', fingerprint, 'op-carry')
    loyalty.transition(bid, actor(store, bid), 'carry', 'Promoción revisada', fingerprint, 'op-carry')

    card = store.card(bid, first)
    assert (card['cycle'], card['stamps'], card['goal'], card['redeemed']) == (2, 3, 5, 0)
    assert card['terms_id'] != old_terms
    protected = store.card(bid, second)
    assert (protected['cycle'], protected['stamps'], protected['goal']) == (2, 0, 5)
    rewards = store.earned_rewards(bid, second)
    assert len(rewards) == 1 and rewards[0]['status'] == 'pending' and rewards[0]['cycle'] == 1
    assert rewards[0]['terms'] and 'Premio nuevo' not in rewards[0]['terms']
    with store.repo.read() as db:
        archive = db.execute('SELECT cycle,stamps,reason FROM card_archive WHERE card_id=?', (first,)).fetchone()
        assert tuple(archive) == (1, 3, 'Promoción revisada')
        transitions = db.execute('SELECT policy,affected FROM loyalty_transitions').fetchall()
        assert [tuple(row) for row in transitions] == [('carry', 2)]


def test_reset_transition_clears_progress_but_never_earned_rewards(platform):
    _, store, bid = platform
    store.publish(bid)
    cid, _ = enroll(store, bid)
    loyalty = store.loyalty()
    with store.repo.transaction() as db:
        db.execute('UPDATE cards SET stamps=goal WHERE id=?', (cid,))
        loyalty.reward(db, store._card(db, bid, cid))
    draft = store.program(bid)
    draft['goal'] = 6
    store.save_program(bid, draft)
    rows, fingerprint = loyalty.impacts(bid, 'reset')
    assert rows[0]['new'] == 0
    loyalty.transition(bid, actor(store, bid), 'reset', 'Reinicio revisado', fingerprint, 'op-reset')
    card = store.card(bid, cid)
    assert (card['cycle'], card['stamps'], card['goal']) == (2, 0, 6)
    rewards = store.earned_rewards(bid, cid)
    assert [(r['cycle'], r['status']) for r in rewards] == [(1, 'pending')]
    with store.repo.read() as db:
        assert db.execute('SELECT policy FROM loyalty_transitions').fetchone()[0] == 'reset'


def test_restart_card_requires_current_version_and_archives(platform):
    _, store, bid = platform
    store.publish(bid)
    cid, _ = enroll(store, bid)
    aid = actor(store, bid)
    with store.repo.transaction() as db:
        db.execute('UPDATE cards SET stamps=2 WHERE id=?', (cid,))
    version = store.card(bid, cid)['version']
    loyalty = store.loyalty()
    with pytest.raises(PlatformError):
        loyalty.restart_card(bid, cid, aid, 'Prueba', version + 1, 'op-restart')
    loyalty.restart_card(bid, cid, aid, 'Prueba', version, 'op-restart')
    loyalty.restart_card(bid, cid, aid, 'Prueba', version, 'op-restart')
    card = store.card(bid, cid)
    assert (card['cycle'], card['stamps']) == (2, 0)
    with store.repo.read() as db:
        assert tuple(db.execute('SELECT cycle,stamps FROM card_archive WHERE card_id=?', (cid,)).fetchone()) == (1, 2)
        assert db.execute('SELECT COUNT(*) FROM loyalty_transitions').fetchone()[0] == 1


def test_scheduled_promotion_applies_restores_and_queues_cleanup(platform):
    _, store, bid = platform
    store.publish(bid)
    cid, _ = enroll(store, bid)
    with store.repo.transaction() as db:
        db.execute('UPDATE cards SET stamps=2 WHERE id=?', (cid,))
    aid = actor(store, bid)
    now = datetime.now(timezone.utc)
    start, end = now - timedelta(minutes=1), now + timedelta(hours=1)
    base = store.program(bid, True)
    loyalty = store.loyalty()
    pid = loyalty.schedule(bid, aid, {
        'name': 'Semana especial', 'goal': 4, 'reward': 'Premio de promoción',
        'conditions': base['conditions'], 'timezone': 'UTC',
        'start_at': start.isoformat(), 'end_at': end.isoformat(),
        'recurrence': 'none', 'policy': 'finish'})
    loyalty.tick(now)
    published = store.program(bid, True)
    assert (published['goal'], published['reward']) == (4, 'Premio de promoción')
    assert store.card(bid, cid)['stamps'] == 2  # finish conserva el ciclo en curso
    with store.repo.read() as db:
        row = db.execute('SELECT state,period FROM loyalty_promotions WHERE id=?', (pid,)).fetchone()
        assert tuple(row) == ('active', 0)
        assert db.execute('SELECT promotion_id FROM programs WHERE business_id=?', (bid,)).fetchone()[0] == pid
    loyalty.tick(end + timedelta(minutes=1))
    restored = store.program(bid, True)
    assert (restored['goal'], restored['reward']) == (base['goal'], base['reward'])
    with store.repo.read() as db:
        assert db.execute('SELECT state FROM loyalty_promotions WHERE id=?', (pid,)).fetchone()[0] == 'ended'

    # Un aviso vencido no se reenvía: el tick solo encola la limpieza por hora.
    campaigns = PushCampaigns(store)
    campaigns.subscribe(bid, cid, valid_subscription())
    campaign = campaigns.prepare(bid, aid, 'Aviso', 'Contenido', (now + timedelta(hours=2)).isoformat())
    campaigns.confirm(bid, aid, campaign)
    with store.repo.transaction() as db:
        db.execute('UPDATE push_campaigns SET expires_at=? WHERE id=?',
                   ((now - timedelta(minutes=1)).isoformat(), campaign))
        assert db.execute("SELECT COUNT(*) FROM wallet_jobs WHERE kind='cleanup'").fetchone()[0] == 0
    loyalty.tick(now)
    with store.repo.read() as db:
        cleanup = db.execute("SELECT id FROM wallet_jobs WHERE kind='cleanup'").fetchone()
        assert cleanup is not None
    WalletWorker(store).run_once(job_id=cleanup[0])
    content, deliveries = campaigns.campaign(bid, campaign)
    assert [row['status'] for row in deliveries] == ['expired']


def test_optional_email_is_stored_audited_and_consented(platform):
    _, store, bid = platform
    store.publish(bid)
    cid, _ = store.enroll(bid, {'name': 'Con correo', 'phone': '541112345010',
                                'consent': 'yes', 'email': 'cliente@example.test'})
    other, _ = store.enroll(bid, {'name': 'Sin correo', 'phone': '541112345011', 'consent': 'yes'})
    assert store.card(bid, cid)['email'] == 'cliente@example.test'
    assert store.card(bid, other)['email'] == ''
    with store.repo.read() as db:
        email_consents = db.execute("SELECT card_id,accepted FROM consents WHERE kind='email'").fetchall()
    assert {tuple(row) for row in email_consents} == {(cid, 1), (other, 0)}
    with pytest.raises(PlatformError):
        store.enroll(bid, {'name': 'Mal correo', 'phone': '541112345012',
                           'consent': 'yes', 'email': 'no-es-correo'})
    store.update_customer(bid, cid, {'name': 'Con correo', 'phone': '541112345010', 'email': ''})
    assert store.card(bid, cid)['email'] == ''
    assert store.customer_audit(bid, cid)[0]['kind'] == 'profile'
    assert store.customer_audit(bid, cid)[0]['detail'] == json.dumps({'fields': ['email']})


def test_deleting_customer_cleans_every_new_child_table(platform):
    _, store, bid = platform
    store.publish(bid)
    cid, _ = enroll(store, bid)
    aid = actor(store, bid)
    loyalty = store.loyalty()
    with store.repo.transaction() as db:
        db.execute('UPDATE cards SET stamps=goal WHERE id=?', (cid,))
        loyalty.archive(db, store._card(db, bid, cid), 'prueba', aid, None)
    PushCampaigns(store).subscribe(bid, cid, valid_subscription())
    store.update_customer(bid, cid, {'name': 'Nombre auditado', 'phone': '541112345678'})
    campaign = PushCampaigns(store).prepare(bid, aid, 'Aviso', 'Contenido',
                                            (datetime.now(timezone.utc) + timedelta(days=1)).isoformat())
    assert store.delete_customer(bid, cid, aid) is False
    with store.repo.read() as db:
        for table in ('cards', 'earned_rewards', 'card_archive', 'customer_audit',
                      'push_subscriptions', 'push_recipients', 'push_deliveries'):
            assert db.execute(f'SELECT COUNT(*) FROM {table}').fetchone()[0] == 0, table
        assert db.execute('SELECT COUNT(*) FROM push_campaigns').fetchone()[0] == 0
        assert not db.execute('SELECT 1 FROM push_campaigns WHERE id=?', (campaign,)).fetchone()


def test_push_subscription_validation_campaign_and_delivery(platform, monkeypatch):
    _, store, bid = platform
    store.publish(bid)
    cid, _ = enroll(store, bid)
    aid = actor(store, bid)
    campaigns = PushCampaigns(store)
    with pytest.raises(PlatformError):
        subscription({**valid_subscription(), 'endpoint': 'https://evil.example.test/push'})
    with pytest.raises(PlatformError):
        subscription({'endpoint': 'https://fcm.googleapis.com/fcm/send/x', 'keys': {'p256dh': 'abc', 'auth': 'abc'}})
    normal = valid_subscription()
    digest = campaigns.subscribe(bid, cid, json.dumps(normal))
    campaigns.subscribe(bid, cid, normal)
    assert campaigns.has_subscription(bid, cid)
    assert [row['id'] for row in campaigns.recipients(bid)] == [cid]
    with store.repo.read() as db:
        assert db.execute('SELECT COUNT(*) FROM push_subscriptions').fetchone()[0] == 1
        assert db.execute('SELECT endpoint_hash FROM push_subscriptions').fetchone()[0] == digest
    campaigns.unsubscribe(bid, cid, normal['endpoint'])
    assert not campaigns.has_subscription(bid, cid)

    campaigns.subscribe(bid, cid, normal)
    campaign = campaigns.prepare(bid, aid, 'Novedad', 'Contenido del aviso',
                                 (datetime.now(timezone.utc) + timedelta(days=1)).isoformat())
    assert campaigns.confirm(bid, aid, campaign) == 1
    content, deliveries = campaigns.campaign(bid, campaign)
    assert len(deliveries) == 1
    sent = {}
    def fake_send(config, target, payload):
        sent.update(target=target, payload=payload)
        return 'sent'
    monkeypatch.setattr('services.push.send', fake_send)
    assert campaigns.deliver(bid, deliveries[0]['id']) == 'sent'
    assert sent['payload']['title'] == 'Novedad' and sent['payload']['body'] == 'Contenido del aviso'
    assert sent['payload']['tag'] == deliveries[0]['id']
    assert campaigns.campaign(bid, campaign)[1][0]['status'] == 'sent'
    assert campaigns.campaign(bid, campaign)[1][0]['recipient_status'] == 'sent'


def test_push_readiness_requires_https_key_and_subject(tmp_path):
    key_file = tmp_path / 'vapid.pem'
    public = ensure_vapid(key_file)
    assert len(public) >= 80 and key_file.stat().st_mode & 0o077 == 0
    env = {'APP_ENV': 'test', 'SECRET_KEY': 'clave-de-prueba-suficientemente-larga-1234',
           'PWA_PUSH_ENABLED': '1', 'PUBLIC_BASE_URL': 'https://loyalty.example.test',
           'PWA_VAPID_SUBJECT': 'mailto:avisos@example.test',
           'PWA_VAPID_PRIVATE_KEY_FILE': str(key_file)}
    assert readiness(Config(env))['ready'] is True
    assert readiness(Config({**env, 'PUBLIC_BASE_URL': 'http://inseguro.test'}))['ready'] is False
    assert readiness(Config({**env, 'PWA_VAPID_SUBJECT': 'texto'}))['ready'] is False
    assert readiness(Config({**env, 'PWA_VAPID_PRIVATE_KEY_FILE': str(tmp_path / 'falta.pem')}))['ready'] is False


def test_graphical_stamp_hero_is_public_immutable_art(setup, transport):
    store, sync, bid, cid, actor_id = setup
    store.config.public_base = 'https://loyalty.example.test'
    assert sync.sync(bid, cid)
    card = store.card(bid, cid)
    object_id = card['object_id']
    expected = f'https://loyalty.example.test/art/terms/{card["terms_id"]}/0.png'
    assert transport.resources['loyaltyObject/' + object_id]['heroImage']['sourceUri']['uri'] == expected
    app = create_app(store.config, database_path=store.repo.path)
    response = app.test_client().get(f'/art/terms/{card["terms_id"]}/0.png')
    assert response.status_code == 200
    assert Image.open(io.BytesIO(response.data)).size == (1032, 812)
    assert app.test_client().get(f'/art/terms/{card["terms_id"]}/99.png').status_code == 404
    store.movement(bid, cid, 'stamp', actor_id)
    assert sync.sync(bid, cid)
    card = store.card(bid, cid)
    assert transport.resources['loyaltyObject/' + object_id]['heroImage']['sourceUri']['uri'].endswith('/1.png')


def test_editor_uses_compact_tabs_swatches_and_essential_card_defaults(platform):
    app, store, bid = platform
    client = app.test_client()
    login(client)
    html = client.get('/business/program').get_data(as_text=True)
    assert html.count('role="tabpanel"') == 2
    assert 'data-wysiwyg' in html and 'data-preview-container' not in html
    assert 'data-editor-card' in html and 'Detalles de la tarjeta' in html
    assert 'data-editor-panel hidden' not in html  # Sin JS siguen visibles y usables.
    assert 'role="tab"' in html and 'aria-selected="true"' in html
    assert html.count('type="color"') == 1 and 'Elegir color de tarjeta' in html
    assert 'data-custom-template' in html and 'data-field-add' in html
    assert 'placeholder="URL' not in html
    assert 'data-upload="hero"' in html and 'Sellos gráficos' in html
    program = store.program(bid)
    assert list(DEFAULT_VISIBLE) == []
    assert program['visible_fields'] == list(DEFAULT_VISIBLE)
    for key in DEFAULT_VISIBLE:
        assert f'value="{key}" checked' in html
    for key in ('description', 'conditions', 'reward', 'status', 'remaining'):
        assert f'value="{key}" checked' not in html
    assert 'data-details-empty' in html and 'data-stamps-toggle' in html
    assert 'Premios · automático' not in html and 'Titular · ejemplo' not in html


def test_customer_profile_email_optional_and_push_optin_gated(platform):
    app, store, bid = platform
    store.publish(bid)
    cid, _ = enroll(store, bid)
    client = app.test_client()
    with client.session_transaction() as session:
        session['card:' + bid] = cid
    html = client.get('/p/gol-dorado/profile').get_data(as_text=True)
    assert 'Correo electrónico (opcional)' in html
    assert 'data-push-toggle' not in html  # Desarrollo no simula avisos push.
