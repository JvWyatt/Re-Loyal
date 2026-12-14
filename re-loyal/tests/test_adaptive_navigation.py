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














def test_customer_rewards_page_and_navigation(platform):
    app, store, bid = platform
    store.publish(bid)
    customer = app.test_client()
    assert post(customer, '/p/gol-dorado', {'name': 'Alex', 'phone': '541112345678', 'consent': 'yes', 'birth_date': '1990-05-17'}).status_code == 303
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
    assert [b.name for b in backups] == ['v6.pre-v7.sqlite3', 'v6.pre-v8.sqlite3', 'v6.pre-v9.sqlite3', 'v6.pre-v10.sqlite3', 'v6.pre-v11.sqlite3']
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
