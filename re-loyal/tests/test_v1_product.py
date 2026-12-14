"""Primera versión comercial: registro, recuperación, escaneo, mensajes, panel y demostración."""
import re
import sqlite3
from datetime import date, timedelta

import pytest

from domain.program import PlatformError
from services.demo import DEMO_CUSTOMERS, restore_demo
from services.messaging import Messaging, next_birthday
from tests.test_platform import actor, csrf, enroll, login, platform, post  # noqa: F401


@pytest.fixture(autouse=True)
def published(platform):
    _, store, bid = platform
    store.publish(bid)


def register(store, bid, name, phone, birth='1990-05-17'):
    return store.enroll(bid, {'name': name, 'phone': phone, 'consent': 'yes', 'birth_date': birth})[0]


def second_business(store):
    other = store.create_business('Café Oliva', 'cafe-oliva', 'cafe@reloyal.test', 'Cafe-Prueba-2026!')
    store.publish(other)
    return other


# ---- registro y recuperación -------------------------------------------------------------
def test_enrollment_requires_birth_date_and_stores_it(platform):
    _, store, bid = platform
    with pytest.raises(PlatformError, match='nacimiento'):
        store.enroll(bid, {'name': 'Ana', 'phone': '541100000001', 'consent': 'yes'})
    with pytest.raises(PlatformError, match='inválida'):
        store.enroll(bid, {'name': 'Ana', 'phone': '541100000001', 'consent': 'yes', 'birth_date': '3000-01-01'})
    cid = register(store, bid, 'Ana', '541100000001', '1988-02-29')
    assert store.card(bid, cid)['birth_date'] == '1988-02-29'


def test_qr_identifier_is_opaque(platform):
    _, store, bid = platform
    cid = register(store, bid, 'Ana Pérez', '541100000002')
    assert re.fullmatch(r'[0-9a-f]{32}', cid)
    assert '541100000002' not in cid and 'ana' not in cid.lower()


def test_recovery_with_phone_and_birth_date(platform):
    app, store, bid = platform
    cid = register(store, bid, 'Ana', '541100000003', '1991-07-04')
    assert store.recover(bid, '541100000003', '1991-07-04') == cid
    for phone, birth in (('541100000003', '1991-07-05'), ('541199999999', '1991-07-04'), ('541100000003', '')):
        with pytest.raises(PlatformError) as error:
            store.recover(bid, phone, birth)
        assert str(error.value) == 'Teléfono o fecha de nacimiento incorrectos.'
    client = app.test_client()
    assert post(client, '/p/gol-dorado/recover', {'phone': '541100000003', 'birth_date': '1991-07-04'}).status_code == 303
    assert b'Ana' in client.get('/p/gol-dorado/card').data


def test_recovery_failures_are_rate_limited(platform):
    app, store, bid = platform
    register(store, bid, 'Ana', '541100000004', '1991-07-04')
    client = app.test_client()
    codes = [post(client, '/p/gol-dorado/recover', {'phone': '541100000004', 'birth_date': '2000-01-01'}).status_code
             for _ in range(12)]
    assert codes[0] == 400 and set(codes[10:]) == {400}
    assert post(client, '/p/gol-dorado/recover', {'phone': '541100000004', 'birth_date': '1991-07-04'}).status_code == 400


def test_card_without_birth_date_cannot_be_recovered_by_date(platform):
    _, store, bid = platform
    cid = register(store, bid, 'Ana', '541100000005')
    with store.repo.transaction() as db:
        db.execute('UPDATE cards SET birth_date=NULL WHERE id=?', (cid,))
    with pytest.raises(PlatformError):
        store.recover(bid, '541100000005', '')


# ---- escaneo y sellos ---------------------------------------------------------------------
def test_stamp_flow_daily_limit_idempotency_reward_and_new_cycle(platform):
    _, store, bid = platform
    me = actor(store, bid)
    cid = register(store, bid, 'Ana', '541100000006')
    assert store.movement(bid, cid, 'stamp', me, operation_key='a') == 'stamp'
    assert store.movement(bid, cid, 'stamp', me, operation_key='a') == 'repeated'   # doble toque
    with pytest.raises(PlatformError, match='hoy'):
        store.movement(bid, cid, 'stamp', me, operation_key='b')
    assert store.card(bid, cid)['stamps'] == 1
    goal = store.card(bid, cid)['goal']
    with store.repo.transaction() as db:   # la meta se completa sin esperar días
        db.execute('UPDATE cards SET stamps=? WHERE id=?', (goal, cid))
        db.execute("DELETE FROM movements WHERE card_id=? AND kind='stamp'", (cid,))
        card = dict(db.execute('SELECT * FROM cards WHERE id=?', (cid,)).fetchone())
        store.loyalty().reward(db, card)
    with pytest.raises(PlatformError, match='entrega la recompensa'):
        store.movement(bid, cid, 'stamp', me, operation_key='c')
    store.movement(bid, cid, 'redeem', me, operation_key='d')
    card = store.card(bid, cid)
    assert (card['stamps'], card['redeemed'], card['cycle']) == (0, 0, 2)   # empieza solo el ciclo nuevo
    assert [r['status'] for r in store.earned_rewards(bid, cid)] == ['redeemed']
    store.movement(bid, cid, 'stamp', me, operation_key='e')
    assert store.card(bid, cid)['stamps'] == 1


def test_scan_page_stamp_and_unknown_code(platform):
    app, store, bid = platform
    cid = register(store, bid, 'Ana', '541100000007')
    owner = app.test_client()
    login(owner)
    page = owner.get(f'/business/scan?code={cid}').data
    assert b'Ana' in page and 'Dar un sello'.encode() in page
    assert post(owner, f'/business/customers/{cid}/stamp', {'operation_key': 'k1'}).status_code == 303
    assert store.card(bid, cid)['stamps'] == 1
    unknown = owner.get('/business/scan?code=no-existe')
    assert unknown.status_code == 200 and 'No encontramos esa tarjeta'.encode() in unknown.data


# ---- separación entre comercios ----------------------------------------------------------
def test_businesses_are_isolated_everywhere(platform):
    app, store, bid = platform
    other = second_business(store)
    mine = register(store, bid, 'Cliente de Gol', '541100000008')
    theirs, _ = store.enroll(other, {'name': 'Cliente de Café', 'phone': '541100000009',
                                     'consent': 'yes', 'birth_date': '1990-05-17'})
    cafe = app.test_client()
    csrf(cafe)
    assert post(cafe, '/login', {'email': 'cafe@reloyal.test', 'password': 'Cafe-Prueba-2026!'}).status_code == 303
    assert b'Cliente de Caf' in cafe.get('/business/customers').data
    assert b'Cliente de Gol' not in cafe.get('/business/customers').data
    assert b'Cliente de Gol' not in cafe.get(f'/business/scan?code={mine}').data
    assert cafe.get(f'/business/customers/{mine}').status_code == 400
    assert post(cafe, f'/business/customers/{mine}/stamp', {'operation_key': 'x'}).status_code == 400
    assert store.card(bid, mine)['stamps'] == 0
    members = Messaging(store).members(other, 'all', {})
    assert [m['id'] for m in members] == [theirs]
    with pytest.raises(PlatformError):
        Messaging(store).prepare(other, actor(store, other), 'all', None, 'Hola', [mine])


# ---- mensajes y segmentación -------------------------------------------------------------
def test_segments_use_real_data(platform):
    _, store, bid = platform
    me = actor(store, bid)
    today = date(2026, 6, 10)
    soon = register(store, bid, 'Cumple pronto', '541100000010', '1990-06-14')
    later = register(store, bid, 'Cumple lejos', '541100000011', '1990-12-25')
    bday_today = register(store, bid, 'Cumple hoy', '541100000012', '1985-06-10')
    leap = register(store, bid, 'Bisiesto', '541100000013', '1992-02-29')
    near = register(store, bid, 'Casi lista', '541100000014')
    fresh = register(store, bid, 'Sin sellos', '541100000015')
    with store.repo.transaction() as db:
        goal = db.execute('SELECT goal FROM cards WHERE id=?', (near,)).fetchone()[0]
        db.execute('UPDATE cards SET stamps=? WHERE id=?', (goal - 1, near))
        db.execute("UPDATE cards SET created_at='2020-01-01T00:00:00+00:00' WHERE id IN (?,?)", (later, soon))
    msg = Messaging(store)
    ids = lambda segment, option=None: {m['id'] for m in msg.members(bid, *msg.normalize(segment, option), today=today)}  # noqa: E731
    assert ids('birthday', 7) == {soon, bday_today}
    assert ids('birthday', 30) == {soon, bday_today}
    assert later not in ids('birthday', 30) and leap not in ids('birthday', 30)
    assert ids('near', 1) == {near} and fresh not in ids('near', 3)
    assert ids('new', 7) == {bday_today, leap, near, fresh}
    assert ids('all') == {soon, later, bday_today, leap, near, fresh}
    assert next_birthday(date(1992, 2, 29), date(2027, 2, 1)) == date(2027, 2, 28)
    with pytest.raises(PlatformError):
        msg.normalize('marketing')
    with pytest.raises(PlatformError):
        msg.normalize('near', 99)
    assert me


def test_draft_is_independent_from_the_card_and_never_pretends_to_send(platform):
    _, store, bid = platform
    me = actor(store, bid)
    a = register(store, bid, 'Ana', '541100000020')
    b = register(store, bid, 'Beto', '541100000021')
    before_program = store.program(bid)
    with store.repo.read() as db:
        jobs_before = db.execute('SELECT COUNT(*) FROM wallet_jobs').fetchone()[0]
        versions_before = {r['id']: r['version'] for r in db.execute('SELECT id,version FROM cards')}
    msg = Messaging(store)
    draft = msg.prepare(bid, me, 'all', None, 'Hola, esta semana 2x1', [a])   # Beto quitado a mano
    result = msg.send(bid, me, draft)
    assert result['delivered'] is False and 'No se envió nada' in result['reason']
    with store.repo.read() as db:
        row = dict(db.execute('SELECT * FROM message_drafts WHERE id=?', (draft,)).fetchone())
        recipients = [r[0] for r in db.execute('SELECT card_id FROM message_recipients WHERE draft_id=?', (draft,))]
        assert db.execute('SELECT COUNT(*) FROM wallet_jobs').fetchone()[0] == jobs_before
        assert {r['id']: r['version'] for r in db.execute('SELECT id,version FROM cards')} == versions_before
    assert recipients == [a] and b not in recipients
    assert (row['status'], row['segment_size']) == ('prepared', 2)          # segmento 2, selección final 1
    assert store.program(bid) == before_program                              # la tarjeta no se toca
    assert msg.history(bid)[0]['recipients'] == 1
    with pytest.raises(PlatformError, match='Selecciona'):
        msg.prepare(bid, me, 'all', None, 'Hola', [])
    with pytest.raises(PlatformError, match='mensaje'):
        msg.prepare(bid, me, 'all', None, '   ', [a])


def test_messages_page_flow(platform):
    app, store, bid = platform
    a = register(store, bid, 'Ana', '541100000022')
    b = register(store, bid, 'Beto', '541100000023')
    owner = app.test_client()
    login(owner)
    page = owner.get('/business/messages?segment=all').data.decode()
    assert 'Ana' in page and 'Beto' in page and 'Enviar' in page
    assert 'todavía no está conectado' in page
    assert owner.get('/business/messages?segment=inventado').status_code == 400
    response = post(owner, '/business/messages', {'segment': 'all', 'body': 'Hola', 'cards': [a]})
    assert response.status_code == 303
    assert 'No se envió nada' in owner.get('/business/messages').data.decode()
    with store.repo.read() as db:
        assert db.execute('SELECT COUNT(*) FROM message_recipients').fetchone()[0] == 1
    # El envío no se puede disparar sin destinatarios
    assert post(owner, '/business/messages', {'segment': 'all', 'body': 'Hola'}).status_code == 400
    assert b


# ---- panel y navegación ------------------------------------------------------------------
def test_dashboard_numbers_and_page(platform):
    app, store, bid = platform
    me = actor(store, bid)
    owner = app.test_client()
    login(owner)
    assert 'Tu programa está listo'.encode() in owner.get('/business/').data
    a = register(store, bid, 'Ana', '541100000024')
    register(store, bid, 'Beto', '541100000025')
    store.movement(bid, a, 'stamp', me, operation_key='s1')
    stats = store.dashboard(bid)
    assert (stats['customers'], stats['new30'], stats['stamps7'], stats['stamps30'], stats['active30']) == (2, 2, 1, 1, 1)
    assert len(stats['series']) == 14 and stats['series'][-1]['n'] == 1
    page = owner.get('/business/').data.decode()
    assert 'Sellos por día' in page and 'Clientes' in page


def test_navigation_has_the_six_sections(platform):
    app, _, _ = platform
    owner = app.test_client()
    login(owner)
    page = owner.get('/business/').data.decode()
    nav = page[page.index('app-navigation'):page.index('</nav>', page.index('app-navigation'))]
    labels = re.findall(r'class="nav-label">([^<]+)<', nav)
    assert labels == ['Inicio', 'Clientes', 'Escanear', 'Tarjeta', 'Mensajes', 'Negocio']
    for path in ('/business/customers', '/business/customers/new', '/business/program', '/business/messages',
                 '/business/settings', '/business/scan', '/business/qr'):
        assert owner.get(path).status_code == 200, path
    for removed in ('/business/promotions', '/business/team', '/business/push', '/business/activity'):
        assert owner.get(removed).status_code == 404, removed


def test_merchant_can_register_a_customer(platform):
    app, store, bid = platform
    owner = app.test_client()
    login(owner)
    response = post(owner, '/business/customers/new', {'name': 'Luz', 'phone': '541100000026',
                                                      'birth_date': '1995-03-02'})
    assert response.status_code == 303
    card = store.cards(bid)[0]
    assert (card['name'], card['birth_date']) == ('Luz', '1995-03-02')
    assert post(owner, '/business/customers/new', {'name': 'Luz', 'phone': '541100000026',
                                                  'birth_date': '1995-03-02'}).status_code == 400


# ---- migración y demostración ------------------------------------------------------------
def test_v9_migration_is_additive(tmp_path):
    from repositories.migrations import _upgrade, migrate
    path = tmp_path / 'old.sqlite3'
    migrate(path)
    with sqlite3.connect(path) as db:
        tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        columns = {r[1] for r in db.execute('PRAGMA table_info(cards)')}
        assert {'message_drafts', 'message_recipients', 'wallet_campaigns', 'loyalty_promotions'} <= tables
        assert 'birth_date' in columns
        assert db.execute('PRAGMA user_version').fetchone()[0] == 9
    assert _upgrade


def test_restore_demo_keeps_accounts_and_adds_ten_customers(platform, tmp_path):
    app, store, bid = platform
    config = store.config
    config.database = store.repo.path
    with store.repo.read() as db:
        before = {r['email']: r['password_hash'] for r in db.execute('SELECT email,password_hash FROM users')}
        owner_id = db.execute("SELECT id FROM users WHERE email='gol@reloyal.test'").fetchone()['id']
    real = register(store, bid, 'Cliente real', '541100000030')       # no es de demostración
    result = restore_demo(config)
    assert result['accounts'] == 'conservadas' and result['demo_customers'] == len(DEMO_CUSTOMERS)
    assert result['backup'] and sqlite3.connect(result['backup']).execute('SELECT COUNT(*) FROM cards').fetchone()[0] == 1
    with sqlite3.connect(store.repo.path) as db:
        db.row_factory = sqlite3.Row
        assert {r['email']: r['password_hash'] for r in db.execute('SELECT email,password_hash FROM users')} == before
        assert db.execute("SELECT id FROM users WHERE email='gol@reloyal.test'").fetchone()['id'] == owner_id
        assert db.execute("SELECT slug FROM businesses").fetchone()['slug'] == 'gol-dorado'
        assert db.execute('SELECT COUNT(*) FROM cards').fetchone()[0] == len(DEMO_CUSTOMERS) + 1
        assert db.execute('SELECT 1 FROM cards WHERE id=?', (real,)).fetchone()
        assert db.execute("SELECT COUNT(*) FROM cards WHERE test_batch='demo'").fetchone()[0] == len(DEMO_CUSTOMERS)
        assert db.execute('SELECT COUNT(*) FROM wallet_jobs').fetchone()[0] == 0   # la demo nunca llama a Google
        assert db.execute('PRAGMA foreign_key_check').fetchall() == []
    # Entra con las credenciales de siempre y ve datos en el panel y en la segmentación.
    fresh = app.test_client()
    assert login(fresh).status_code == 303
    stats = store.dashboard(bid)
    assert stats['customers'] == len(DEMO_CUSTOMERS) + 1 and stats['stamps30'] > 0 and stats['ready'] >= 1
    msg = Messaging(store)
    assert msg.members(bid, 'birthday', {'days': 7}, today=date.today())
    assert msg.members(bid, 'near', {'remaining': 2}) and msg.members(bid, 'new', {'days': 7})
    again = restore_demo(config)                       # repetible sin duplicar
    assert again['demo_customers'] == len(DEMO_CUSTOMERS)


def test_restore_demo_on_empty_install_creates_documented_accounts(tmp_path):
    from config import Config
    config = Config({'SECRET_KEY': 'test-only-stable-key', 'GOOGLE_WALLET_MODE': 'demo'})
    config.database = tmp_path / 'fresh.sqlite3'
    result = restore_demo(config)
    assert result['accounts'] == 'creadas' and result['backup'] is None
    from app import create_app
    app = create_app(config, database_path=config.database)
    app.testing = True
    client = app.test_client()
    assert login(client, admin=True).status_code == 303
    assert (today := date.today()) and timedelta(days=1)
