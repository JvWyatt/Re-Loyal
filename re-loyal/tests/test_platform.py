"""Recorridos del producto, aislamiento y transacciones; sin red Google real."""
import io
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import Mock

import pytest
from PIL import Image

from app import create_app
from config import Config
from domain.program import PlatformError, default_program
from repositories.platform import PlatformRepository
from services.google_wallet import WalletError
from services.platform_service import PlatformService
from services.wallet_sync import WalletSync


@pytest.fixture
def platform(tmp_path):
    config = Config({'SECRET_KEY': 'test-only-stable-key', 'GOOGLE_WALLET_MODE': 'demo'})
    app = create_app(config, database_path=tmp_path / 'platform.sqlite3')
    app.testing = True
    store = app.extensions['platform']
    store.seed()
    bid = store.business(slug='gol-dorado')['id']
    return app, store, bid


def csrf(client, path='/login'):
    client.get(path)
    with client.session_transaction() as s:
        return s['csrf']


def post(client, path, data=None):
    with client.session_transaction() as s:
        token = s.get('csrf')
        business_context = s.get('managed_business_id')
    if not token:
        token = csrf(client)
    if business_context and path.startswith('/business/'):
        from web.security import bound_csrf
        token = bound_csrf(token, business_context)
    return client.post(path, data={'csrf': token, **({'business_context': business_context} if business_context else {}), **(data or {})})


def login(client, admin=False):
    csrf(client)
    return post(client, '/login', {'email': 'admin@reloyal.test' if admin else 'gol@reloyal.test',
                                'password': 'Admin-Demo-2026!' if admin else 'GolDorado-Demo-2026!'})


def enroll(store, bid, number='541112345678', name='Alex'):
    return store.enroll(bid, {'name': name, 'phone': number, 'consent': 'yes', 'birth_date': '1990-05-17'})


def actor(store, bid):
    with store.repo.transaction() as db:
        return db.execute('SELECT id FROM users WHERE business_id=?', (bid,)).fetchone()[0]


def test_full_http_journey(platform, monkeypatch):
    app, store, bid = platform
    monkeypatch.setattr('services.google_wallet.AuthorizedSession', lambda *a, **k: pytest.fail('DEMO called Google'))
    admin, business, customer = (app.test_client() for _ in range(3))
    assert login(admin, True).status_code == 303
    assert b'Gol Dorado' in admin.get('/admin/').data
    assert login(business).status_code == 303
    assert business.get('/business/').status_code == 200
    design = store.program(bid)
    design['name'] = 'Club de la cancha'
    design['reward'] = 'Cancha gratis'
    assert post(business, '/business/program', design).status_code == 303
    assert customer.get('/p/gol-dorado').status_code == 400
    assert post(business, '/business/publish').status_code == 303
    assert business.get('/business/qr.png').mimetype == 'image/png'
    assert b'<strong>Cancha gratis</strong>' in customer.get('/p/gol-dorado').data  # el premio es el título
    response = post(customer, '/p/gol-dorado', {'name': 'Alex', 'phone': '+54 11 1234 5678', 'consent': 'yes', 'birth_date': '1990-05-17',
                                              'stamps': '100', 'business_id': 'attacker'})
    assert response.status_code == 303
    card = store.cards(bid)[0]
    assert card['stamps'] == 0 and card['wallet_state'] == 'disabled'
    assert customer.get('/p/gol-dorado/card').status_code == 200
    assert customer.get('/p/gol-dorado/card.png').mimetype == 'image/png'
    assert post(business, f'/business/customers/{card["id"]}/stamp').status_code == 303
    assert store.card(bid, card['id'])['stamps'] == 1
    assert b'1 de 7 sellos' in customer.get('/p/gol-dorado/card').data
    assert len(store.history(bid, card['id'])) == 1
    assert post(business, f'/business/customers/{card["id"]}/stamp').status_code == 400
    assert len(store.history(bid, card['id'])) == 1


@pytest.mark.parametrize('path', ['/admin/', '/business/', '/business/customers', '/business/program', '/business/settings'])
def test_login_required(platform, path):
    assert platform[0].test_client().get(path).status_code == 302


def test_roles_csrf_and_escape(platform):
    app, store, bid = platform
    c = app.test_client()
    assert c.post('/login', data={}).status_code == 400
    assert login(c).status_code == 303
    assert c.get('/admin/').status_code == 403
    assert c.post('/business/publish', data={'csrf': 'á'}).status_code == 400
    store.publish(bid)
    customer = app.test_client()
    csrf(customer, '/p/gol-dorado')
    assert post(customer, '/p/gol-dorado', {'name': '<script>alert(1)</script>', 'phone': '123456789',
                                          'consent': 'yes', 'birth_date': '1990-05-17'}).status_code == 303
    html = customer.get('/p/gol-dorado/card').get_data(as_text=True)
    assert '<script>alert' not in html and '&lt;script&gt;' in html
    assert 'PRIVATE KEY' not in html
    assert str(app.extensions['platform'].config.credentials_file) not in html


def test_tenant_isolation_duplicate_and_recovery(platform):
    app, store, bid = platform
    other = store.create_business('Otro', 'otro', 'otro@example.test', 'Another-Demo-2026!')
    store.publish(bid)
    store.publish(other)
    cid, secret = enroll(store, bid)
    oid, _ = enroll(store, other)
    assert cid != oid
    with pytest.raises(PlatformError):
        store.card(other, cid)
    with pytest.raises(PlatformError):
        store.movement(other, cid, 'stamp', actor(store, other))
    with pytest.raises(PlatformError):
        store.movement(bid, cid, 'stamp', actor(store, other))
    with pytest.raises(PlatformError):
        enroll(store, bid)
    assert store.recover(bid, '541112345678', code=secret) == cid
    with pytest.raises(PlatformError):
        store.recover(other, '541112345678', code=secret)
    with pytest.raises(PlatformError):
        store.recover(bid, '541112345678', '')
    assert len(store.cards(bid)) == 1
    assert len(store.cards(other)) == 1
    customer = app.test_client()
    csrf(customer, '/p/gol-dorado/recover')
    assert post(customer, '/p/gol-dorado/recover', {'phone': '541112345678', 'recovery_code': secret}).status_code == 303
    # El aislamiento entre locales se mantiene: la tarjeta ajena nunca se muestra; se ofrece el alta.
    response = customer.get('/p/otro/card')
    assert response.status_code == 302
    assert response.headers['Location'].endswith('/p/otro')
    assert b'Alex' not in response.get_data()
    assert b'Alex' in customer.get('/p/gol-dorado/card').data


def test_concurrent_enrollment_and_stamp(platform):
    _, store, bid = platform
    store.publish(bid)
    def register(_):
        try:
            return enroll(store, bid)[0]
        except PlatformError:
            return None
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(register, range(2)))
    assert sum(x is not None for x in results) == 1
    cid = store.cards(bid)[0]['id']
    aid = actor(store, bid)
    def stamp(_):
        try:
            store.movement(bid, cid, 'stamp', aid)
            return True
        except PlatformError:
            return False
    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sum(pool.map(stamp, range(2))) == 1
    assert store.card(bid, cid)['stamps'] == 1


def test_reward_single_redemption(platform):
    _, store, bid = platform
    p = store.program(bid)
    p['goal'] = 1
    store.save_program(bid, p)
    store.publish(bid)
    cid, _ = enroll(store, bid)
    aid = actor(store, bid)
    with pytest.raises(PlatformError):
        store.movement(bid, cid, 'redeem', aid)
    store.movement(bid, cid, 'stamp', aid)
    store.movement(bid, cid, 'redeem', aid)
    with pytest.raises(PlatformError):
        store.movement(bid, cid, 'redeem', aid)
    with pytest.raises(PlatformError):
        store.movement(bid, cid, 'stamp', aid)
    assert store.card(bid, cid)['cycle'] == 2   # entregada la recompensa, la tarjeta nueva empieza sola
    assert [r['status'] for r in store.earned_rewards(bid, cid)] == ['redeemed']
    assert len(store.history(bid, cid)) == 2


def test_publish_draft_preserves_balance_and_goal(platform):
    _, store, bid = platform
    store.publish(bid)
    cid, _ = enroll(store, bid)
    store.movement(bid, cid, 'stamp', actor(store, bid))
    p = store.program(bid)
    p['reward'] = 'Nueva descripción'
    store.save_program(bid, p)
    assert store.program(bid, True)['reward'] != p['reward']
    store.publish(bid)
    assert store.program(bid, True)['reward'] == p['reward']
    assert store.card(bid, cid)['stamps'] == 1
    original_terms = store.card(bid, cid)['terms_id']
    p['goal'] = 8
    store.save_program(bid, p)
    store.publish(bid)
    # El programa nuevo rige para ciclos vacíos; el ciclo en curso conserva su meta y condiciones.
    assert store.program(bid, True)['goal'] == 8
    card = store.card(bid, cid)
    assert card['goal'] == 7 and card['stamps'] == 1 and card['terms_id'] == original_terms
    with store.repo.read() as db:
        assert db.execute("SELECT body FROM loyalty_terms WHERE id=?", (card['terms_id'],)).fetchone()[0]




def test_disabled_business(platform):
    app, store, bid = platform
    store.publish(bid)
    business = app.test_client()
    login(business)
    store.edit_business(bid, 'Gol Dorado', False, 'gol@reloyal.test')
    assert business.get('/business/').status_code == 302
    assert app.test_client().get('/p/gol-dorado').status_code == 400


def test_admin_create_edit_and_no_reset(platform):
    app, store, bid = platform
    admin = app.test_client()
    login(admin, True)
    assert post(admin, '/admin/', {'name': 'Café', 'slug': 'cafe', 'email': 'cafe@example.test',
                                   'password': 'Cafe-Demo-2026!'}).status_code == 303
    assert len(store.businesses()) == 2
    with pytest.raises(PlatformError):
        store.seed()
    assert len(store.businesses()) == 2


def test_image_upload_and_tenant_validation(platform):
    app, store, bid = platform
    business = app.test_client()
    login(business)
    out = io.BytesIO()
    Image.new('RGB', (60,60), 'green').save(out, 'PNG')
    with business.session_transaction() as s:
        token = s['csrf']
    response = business.post('/business/upload', data={'csrf': token, 'image': (io.BytesIO(out.getvalue()), 'a.png')},
                             headers={'Accept':'application/json'})
    assert response.status_code == 200
    uri = response.json['url']
    assert business.get(uri).mimetype == 'image/png'
    other = store.create_business('Other','other','other@example.test','Other-Demo-2026!')
    p = store.program(other)
    p['logo'] = uri
    with pytest.raises(PlatformError):
        store.save_program(other, p)
    response = business.post('/business/upload',data={'csrf':token,'image':(io.BytesIO(b'<script/>'),'a.svg')})
    assert response.status_code == 400


def test_wallet_art_no_personal_data(platform):
    app, store, bid = platform
    store.publish(bid)
    image = app.test_client().get(f'/art/{bid}/1/3.png')
    assert image.status_code == 200 and image.mimetype == 'image/png'
    assert Image.open(io.BytesIO(image.data)).size == (1032,812)
    assert app.test_client().get(f'/art/{bid}/1/99.png').status_code == 404


def test_rate_limit_and_unknown_database(platform, tmp_path):
    _, store, _ = platform
    for _ in range(2):
        store.limit('test',2)
    with pytest.raises(PlatformError):
        store.limit('test',2)
    import sqlite3
    path = tmp_path/'unknown.sqlite3'
    with sqlite3.connect(path) as db:
        db.execute('CREATE TABLE precious(data TEXT)')
    before = path.read_bytes()
    with pytest.raises(ValueError):
        PlatformRepository(path)
    assert path.read_bytes() == before




@pytest.fixture
def real_store(tmp_path, real_config):
    store=PlatformService(tmp_path/'real.db',real_config);store.seed()
    bid=store.business(slug='gol-dorado')['id'];store.publish(bid)
    return store,bid


def test_wallet_outage_retries_same_ids(real_store, monkeypatch):
    store,bid=real_store
    cid,_=enroll(store,bid)
    sync=WalletSync(store)
    monkeypatch.setattr(sync.wallet,'sync_program',Mock(return_value=None))
    insert=Mock(side_effect=WalletError('Google temporalmente no disponible'))
    monkeypatch.setattr(sync.wallet,'sync_card',insert)
    assert not sync.sync(bid,cid)
    before=store.card(bid,cid)
    assert before['wallet_state']=='pending' and before['attempts']==1
    store.movement(bid,cid,'stamp',actor(store,bid))
    insert.side_effect=None; insert.return_value=True
    assert sync.sync(bid,cid)
    after=store.card(bid,cid)
    assert after['object_id']==before['object_id']
    assert after['stamps']==1 and after['has_users']==1 and after['wallet_state']=='ready'
    assert sync.link(bid,cid).startswith('https://pay.google.com/gp/v/save/')
    assert insert.call_args.args[2]['stamps']==1


def test_pending_class_never_creates_card(real_store,monkeypatch):
    store,bid=real_store;cid,_=enroll(store,bid);sync=WalletSync(store)
    monkeypatch.setattr(sync.wallet,'sync_program',Mock(side_effect=WalletError('Clase pendiente de aprobación')))
    create=Mock();monkeypatch.setattr(sync.wallet,'sync_card',create)
    assert not sync.sync(bid,cid)
    create.assert_not_called()
    assert store.card(bid,cid)['wallet_state']=='pending'
    assert sync.link(bid,cid) is None


def test_wallet_version_race_remains_pending(real_store,monkeypatch):
    store,bid=real_store;cid,_=enroll(store,bid);sync=WalletSync(store)
    monkeypatch.setattr(sync.wallet,'sync_program',lambda *a:None)
    def race(*args):
        store.movement(bid,cid,'stamp',actor(store,bid))
        return False
    monkeypatch.setattr(sync.wallet,'sync_card',race)
    assert sync.sync(bid,cid)
    card=store.card(bid,cid)
    assert card['wallet_state']=='pending' and card['wallet_version']<card['version']


def test_wallet_lease_and_publication_race(real_store,monkeypatch):
    store,bid=real_store;cid,_=enroll(store,bid);sync=WalletSync(store)
    def race(*args):
        assert not sync.sync(bid,cid)
        p=store.program(bid);p['name']='Updated club';store.save_program(bid,p);store.publish(bid)
    monkeypatch.setattr(sync.wallet,'sync_program',race)
    monkeypatch.setattr(sync.wallet,'sync_card',lambda *a:False)
    sync.sync(bid,cid)
    assert store.card(bid,cid)['wallet_state']=='pending'


def test_invalid_issuer_never_poison_ids(real_store):
    store,bid=real_store;cid,_=enroll(store,bid)
    store.config.issuer=''
    assert not WalletSync(store).sync(bid,cid)
    with store.repo.transaction() as db:
        assert db.execute('SELECT class_id FROM programs WHERE business_id=?',(bid,)).fetchone()[0] is None
    assert store.card(bid,cid)['object_id'] is None


def test_consent_audit_and_atomic_events(platform):
    _,store,bid=platform;store.publish(bid);cid,_=enroll(store,bid)
    with store.repo.transaction() as db:
        rows=db.execute('SELECT kind,accepted FROM consents WHERE business_id=? AND card_id=?',(bid,cid)).fetchall()
        assert {(r['kind'],r['accepted']) for r in rows}=={('terms',1)}
    store.update_customer(bid,cid,{'name':'Alexandra','phone':'541112345678','marketing':'yes'})
    store.update_customer(bid,cid,{'name':'Alex','phone':'541112345678'})
    with store.repo.transaction() as db:
        assert db.execute('SELECT COUNT(*) FROM consents WHERE business_id=? AND card_id=?',(bid,cid)).fetchone()[0]==1
        assert db.execute('SELECT COUNT(*) FROM customer_audit WHERE business_id=? AND card_id=?',(bid,cid)).fetchone()[0]==2


def test_password_reset_invalidates_existing_session(platform):
    app,store,bid=platform;business=app.test_client();login(business)
    assert business.get('/business/').status_code==200
    store.edit_business(bid,'Gol Dorado',True,'gol@reloyal.test','A-New-Demo-Password!')
    assert business.get('/business/').status_code==302


def test_outbox_failure_rolls_back_stamp(platform,monkeypatch):
    import sqlite3
    _,store,bid=platform;store.publish(bid);cid,_=enroll(store,bid)
    def fail(*args):raise sqlite3.OperationalError('local injected failure')
    monkeypatch.setattr('services.platform_service.PlatformService.event',lambda self,*a:fail())
    with pytest.raises(sqlite3.OperationalError):
        store.movement(bid,cid,'stamp',actor(store,bid))
    assert store.card(bid,cid)['stamps']==0 and store.history(bid,cid)==[]


def test_composite_tenant_foreign_key(platform):
    import sqlite3
    _,store,bid=platform;store.publish(bid);cid,_=enroll(store,bid)
    other=store.create_business('Other','other','other@fk.test','Another-Demo-2026!')
    with pytest.raises(sqlite3.IntegrityError):
        with store.repo.transaction() as db:
            db.execute('INSERT INTO events VALUES(?,?,?,?,?)',('event-wrong-tenant',other,cid,'stamp','2026-12-06'))
