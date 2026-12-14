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
from services.wallet_design import MAPPER_VERSION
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
    assert len(backups) == 6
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










def test_optional_email_is_stored_audited_and_consented(platform):
    _, store, bid = platform
    store.publish(bid)
    cid, _ = store.enroll(bid, {'name': 'Con correo', 'phone': '541112345010',
                                'consent': 'yes', 'birth_date': '1990-05-17', 'email': 'cliente@example.test'})
    other, _ = store.enroll(bid, {'name': 'Sin correo', 'phone': '541112345011', 'consent': 'yes', 'birth_date': '1990-05-17'})
    assert store.card(bid, cid)['email'] == 'cliente@example.test'
    assert store.card(bid, other)['email'] == ''
    with store.repo.read() as db:
        email_consents = db.execute("SELECT card_id,accepted FROM consents WHERE kind='email'").fetchall()
    assert email_consents == []   # el correo es opcional y ya no genera un consentimiento aparte
    with pytest.raises(PlatformError):
        store.enroll(bid, {'name': 'Mal correo', 'phone': '541112345012',
                           'consent': 'yes', 'birth_date': '1990-05-17', 'email': 'no-es-correo'})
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
    store.update_customer(bid, cid, {'name': 'Nombre auditado', 'phone': '541112345678'})
    with store.repo.transaction() as db:
        db.execute("INSERT INTO message_drafts(id,business_id,actor_id,segment,body,status,created_at,header) "
                   "VALUES('d1',?,?,'all','Aviso de prueba','sent','now','Aviso')", (bid, aid))
        db.execute("INSERT INTO message_recipients(id,draft_id,business_id,card_id) VALUES('r1','d1',?,?)", (bid, cid))
    assert store.delete_customer(bid, cid, aid) is False
    with store.repo.read() as db:
        for table in ('cards', 'earned_rewards', 'card_archive', 'customer_audit',
                      'message_recipients'):
            assert db.execute(f'SELECT COUNT(*) FROM {table}').fetchone()[0] == 0, table
        assert db.execute('SELECT COUNT(*) FROM message_drafts').fetchone()[0] == 1   # el borrador conserva su texto






def test_graphical_stamp_hero_is_public_immutable_art(setup, transport):
    store, sync, bid, cid, actor_id = setup
    store.config.public_base = 'https://loyalty.example.test'
    assert sync.sync(bid, cid)
    card = store.card(bid, cid)
    object_id = card['object_id']
    expected = f'https://loyalty.example.test/art/terms/{card["terms_id"]}/0.png'
    with store.repo.read() as db:
        revision = db.execute('SELECT revision FROM programs WHERE business_id=?', (bid,)).fetchone()[0]
    # `?r=` versiona la URL por revisión de diseño: Google cachea por URL.
    assert transport.resources['loyaltyObject/' + object_id]['heroImage']['sourceUri']['uri'] == f'{expected}?r={revision}-{MAPPER_VERSION}'
    app = create_app(store.config, database_path=store.repo.path)
    response = app.test_client().get(f'/art/terms/{card["terms_id"]}/0.png')
    assert response.status_code == 200
    assert Image.open(io.BytesIO(response.data)).size == (1032, 812)
    assert app.test_client().get(f'/art/terms/{card["terms_id"]}/99.png').status_code == 404
    store.movement(bid, cid, 'stamp', actor_id)
    assert sync.sync(bid, cid)
    card = store.card(bid, cid)
    assert transport.resources['loyaltyObject/' + object_id]['heroImage']['sourceUri']['uri'].split('?')[0].endswith('/1.png')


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
    # Selector integrado en el panel (el nativo podía abrirse fuera de la pantalla).
    assert 'type="color"' not in html and 'data-color-picker' in html and html.count('name="primary"') == 1
    assert 'data-custom-template' in html and 'data-field-add' in html
    assert 'placeholder="URL' not in html
    # Solo dos modalidades: sin interruptor de sellos ni imagen promocional que sustituya la cartilla.
    assert 'data-upload="hero"' not in html and 'data-stamps-toggle' not in html
    assert 'Cartilla' in html and 'Barra' in html and 'data-final-toggle' in html
    program = store.program(bid)
    assert list(DEFAULT_VISIBLE) == []
    assert program['visible_fields'] == list(DEFAULT_VISIBLE)
    for key in DEFAULT_VISIBLE:
        assert f'value="{key}" checked' in html
    for key in ('description', 'conditions', 'reward', 'status', 'remaining'):
        assert f'value="{key}" checked' not in html
    assert 'data-details-empty' in html
    assert 'Premios · automático' not in html and 'Titular · ejemplo' not in html


