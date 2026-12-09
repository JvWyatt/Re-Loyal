"""Navegación por rol, rol Empleado (autorización en servidor), actividad y premios del cliente."""
import sqlite3

import pytest

from domain.program import PlatformError
from repositories.migrations import _upgrade, migrate
from tests.test_platform import csrf, enroll, login, platform, post
from tests.test_durable import legacy

STAFF = ('cajero@gol.test', 'Cajero-Clave-2026!')


def staff_client(app, store, bid):
    store.add_staff(bid, *STAFF)
    client = app.test_client()
    csrf(client)
    assert post(client, '/login', {'email': STAFF[0], 'password': STAFF[1]}).status_code == 303
    return client


def nav_labels(html):
    nav = html.split('<nav class="app-navigation"', 1)[1].split('</nav>', 1)[0]
    return [part.split('<span class="nav-label">')[1].split('</span>')[0]
            for part in nav.split('<a ')[1:] if '<span class="nav-label">' in part]


def test_navigation_per_role(platform):
    app, store, bid = platform
    owner = app.test_client(); login(owner)
    html = owner.get('/business/').get_data(as_text=True)
    assert nav_labels(html)[:4] == ['Inicio', 'Programas', 'Escanear', 'Clientes']
    assert 'data-sheet-open="more-sheet"' in html and 'id="more-sheet"' in html
    staff = staff_client(app, store, bid)
    html = staff.get('/business/').get_data(as_text=True)
    assert nav_labels(html) == ['Inicio', 'Escanear', 'Actividad']
    assert 'more-sheet' not in html and 'Equipo' not in html and 'Clientes' not in html
    admin = app.test_client(); login(admin, True)
    html = admin.get('/admin/').get_data(as_text=True)
    assert nav_labels(html) == ['Negocios', 'Actividad']


@pytest.mark.parametrize('method,path', [
    ('get', '/business/program'), ('get', '/business/customers'), ('get', '/business/settings'),
    ('get', '/business/team'), ('get', '/business/qr'), ('get', '/business/promotions'),
    ('get', '/business/messages'), ('get', '/business/push'), ('post', '/business/publish'),
    ('post', '/business/team'), ('post', '/business/customers/reset')])
def test_staff_is_blocked_by_the_server_not_just_the_menu(platform, method, path):
    app, store, bid = platform
    client = staff_client(app, store, bid)
    response = post(client, path, {'action': 'add', 'email': 'x@y.test', 'password': 'x' * 14}) if method == 'post' else client.get(path)
    assert response.status_code == 403
    assert 'No tienes permiso' in response.get_data(as_text=True)
    assert len(store.staff(bid)) == 1


def test_staff_can_scan_stamp_and_see_activity_but_not_customer_files(platform):
    app, store, bid = platform
    store.publish(bid)
    cid, _ = enroll(store, bid)
    client = staff_client(app, store, bid)
    page = client.get(f'/business/scan?code={cid}').get_data(as_text=True)
    assert 'Dar un sello' in page and 'Eliminar cliente' not in page and 'Estado de Google Wallet' not in page
    assert post(client, f'/business/customers/{cid}/stamp', {'operation_key': 'k1'}).status_code == 303
    assert store.card(bid, cid)['stamps'] == 1
    activity = client.get('/business/activity').get_data(as_text=True)
    assert 'Alex' in activity and STAFF[0] in activity
    assert client.get(f'/business/customers/{cid}').status_code == 403
    assert client.get(f'/business/customers/{cid}/delete').status_code == 403


def test_disabled_staff_loses_access_immediately_and_keeps_history(platform):
    app, store, bid = platform
    store.publish(bid)
    cid, _ = enroll(store, bid)
    client = staff_client(app, store, bid)
    assert post(client, f'/business/customers/{cid}/stamp', {'operation_key': 'k1'}).status_code == 303
    member = store.staff(bid)[0]
    owner = app.test_client(); login(owner)
    assert post(owner, '/business/team', {'action': 'disable', 'user': member['id']}).status_code == 303
    assert client.get('/business/').status_code == 302
    fresh = app.test_client(); csrf(fresh)
    assert post(fresh, '/login', {'email': STAFF[0], 'password': STAFF[1]}).status_code == 400
    assert len(store.history(bid, cid)) == 1
    assert post(owner, '/business/team', {'action': 'enable', 'user': member['id']}).status_code == 303
    assert client.get('/business/').status_code == 200


def test_owner_edits_do_not_touch_staff_accounts_and_tenants_are_isolated(platform):
    app, store, bid = platform
    store.add_staff(bid, *STAFF)
    store.edit_business(bid, 'Gol Dorado', True, 'nuevo@gol.test', 'Otra-Clave-Larga-2026')
    assert [s['email'] for s in store.staff(bid)] == [STAFF[0]]
    other = store.create_business('Otro', 'otro', 'otro@otro.test', 'Otro-Clave-Larga-2026')
    with store.repo.read() as db:
        other_id = db.execute("SELECT id FROM businesses WHERE slug='otro'").fetchone()[0]
    assert store.staff(other_id) == []
    with pytest.raises(PlatformError):
        store.set_staff_active(other_id, store.staff(bid)[0]['id'], False)
    with pytest.raises(PlatformError):
        store.add_staff(bid, STAFF[0], STAFF[1])  # correo repetido
    with pytest.raises(PlatformError):
        store.add_staff(bid, 'corta@gol.test', 'corta')
    assert len(store.businesses()) == 2  # los empleados no duplican locales en administración


def test_owner_team_page_and_activity(platform):
    app, store, bid = platform
    owner = app.test_client(); login(owner)
    assert 'Aún no tienes empleados' in owner.get('/business/team').get_data(as_text=True)
    assert post(owner, '/business/team', {'action': 'add', 'email': STAFF[0], 'password': STAFF[1]}).status_code == 303
    assert STAFF[0] in owner.get('/business/team').get_data(as_text=True)
    assert 'Todavía no hay actividad' in owner.get('/business/activity').get_data(as_text=True)
    assert owner.get('/admin/activity').status_code == 403


def test_customer_rewards_page_and_navigation(platform):
    app, store, bid = platform
    store.publish(bid)
    customer = app.test_client()
    assert post(customer, '/p/gol-dorado', {'name': 'Alex', 'phone': '541112345678', 'consent': 'yes'}).status_code == 303
    html = customer.get('/p/gol-dorado/rewards').get_data(as_text=True)
    assert 'Aún no tienes premios' in html
    nav = html.split('<nav class="customer-navigation"', 1)[1].split('</nav>', 1)[0]
    for label in ('Mis tarjetas', 'Premios', 'Perfil'):
        assert label in nav
    assert app.test_client().get('/p/gol-dorado/card').status_code == app.test_client().get('/p/gol-dorado/rewards').status_code


def test_v7_migration_is_additive_and_preserves_every_account(tmp_path):
    path = tmp_path / 'v6.sqlite3'
    legacy(path, 6)
    with sqlite3.connect(path) as db:
        before = db.execute('SELECT id,email,password_hash,role,business_id FROM users').fetchall()
        movements = db.execute('SELECT COUNT(*) FROM movements').fetchone()[0]
    backups = migrate(path)
    assert [b.name for b in backups] == ['v6.pre-v7.sqlite3']
    with sqlite3.connect(path) as db:
        assert db.execute('SELECT id,email,password_hash,role,business_id FROM users').fetchall() == before
        assert db.execute("SELECT access,disabled FROM users").fetchall() == [('owner', 0)]
        assert db.execute('SELECT COUNT(*) FROM movements').fetchone()[0] == movements
        assert db.execute('PRAGMA foreign_key_check').fetchall() == []
        with pytest.raises(sqlite3.IntegrityError):
            db.execute("UPDATE users SET access='root'")
    assert migrate(path) == []


def test_shell_markup_supports_phones_and_themes(platform):
    app, store, bid = platform
    owner = app.test_client(); login(owner)
    html = owner.get('/business/').get_data(as_text=True)
    assert 'viewport-fit=cover' in html and 'color-scheme' in html
    assert 'data-nav-collapse' in html and 'data-theme-select' in html
    assert '/static/js/theme.js' in html
