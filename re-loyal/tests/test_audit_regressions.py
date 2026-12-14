"""Regresiones del audit: límites por cuenta, aislamiento del worker y presión pública."""
import sqlite3

import pytest

from domain.program import PlatformError
from services.wallet_worker import WalletWorker
from tests.test_platform import actor, csrf, enroll, login, platform, post  # noqa: F401


def test_login_throttle_counts_by_account_not_only_by_peer(platform):
    """La misma cuenta se bloquea aunque el atacante cambie de IP; otras cuentas no se afectan."""
    app, store, bid = platform
    wrong = 'Clave-Equivocada-2026!'
    for _ in range(10):
        with pytest.raises(PlatformError, match='incorrectos'):
            store.login('gol@reloyal.test', wrong, '10.0.0.1')
    # Undécimo intento: la cuenta queda bloqueada aunque venga desde otra IP.
    with pytest.raises(PlatformError, match='Demasiados intentos'):
        store.login('gol@reloyal.test', wrong, '10.0.0.2')
    # Una contraseña correcta tampoco abre la cuenta bloqueada.
    with pytest.raises(PlatformError, match='Demasiados intentos'):
        store.login('gol@reloyal.test', 'GolDorado-Demo-2026!', '10.0.0.3')
    # Otra cuenta conserva su propio margen (el límite anterior era solo por IP).
    with pytest.raises(PlatformError, match='incorrectos'):
        store.login('admin@reloyal.test', wrong, '10.0.0.1')


def test_successful_logins_do_not_exhaust_the_throttle(platform):
    """Entrar bien muchas veces no bloquea al usuario: la cuota cuenta fallos, no usos."""
    app, store, bid = platform
    for _ in range(12):
        account = store.login('gol@reloyal.test', 'GolDorado-Demo-2026!', '10.0.0.1')
        assert account['email'] == 'gol@reloyal.test'
    # El bloqueo por intentos fallidos sigue existiendo.
    wrong = 'Clave-Equivocada-2026!'
    for _ in range(10):
        with pytest.raises(PlatformError, match='incorrectos'):
            store.login('gol@reloyal.test', wrong, '10.0.0.1')
    with pytest.raises(PlatformError, match='Demasiados intentos'):
        store.login('gol@reloyal.test', wrong, '10.0.0.1')


def test_successful_recovery_does_not_exhaust_the_throttle(platform):
    """Recuperar la tarjeta varias veces seguidas no bloquea al cliente de una IP compartida."""
    app, store, bid = platform
    store.publish(bid)
    cid, recovery = enroll(store, bid)
    client = app.test_client()
    token = csrf(client, '/p/gol-dorado/recover')
    for _ in range(12):
        response = client.post('/p/gol-dorado/recover', data={
            'csrf': token, 'phone': '541112345678', 'recovery_code': recovery})
        assert response.status_code == 303
    # Los intentos fallidos sí consumen cuota.
    for _ in range(10):
        blocked = client.post('/p/gol-dorado/recover', data={
            'csrf': token, 'phone': '541112345678', 'recovery_code': 'codigo-equivocado'})
        assert blocked.status_code == 400
    blocked = client.post('/p/gol-dorado/recover', data={
        'csrf': token, 'phone': '541112345678', 'recovery_code': 'codigo-equivocado'})
    assert blocked.status_code == 400
    assert 'Demasiados intentos' in blocked.get_data(as_text=True)


def test_enrollment_throttle_counts_failures_not_registrations(platform):
    """Un local detrás de una IP compartida puede registrar a sus clientes: solo los fallos cuentan."""
    app, store, bid = platform
    store.publish(bid)
    client = app.test_client()
    token = csrf(client, '/p/gol-dorado')
    # Más altas que el antiguo límite de 30: ninguna debe bloquearse.
    for index in range(31):
        response = client.post('/p/gol-dorado', data={
            'csrf': token, 'name': f'Cliente {index}', 'phone': f'54911{index:07d}', 'consent': 'yes', 'birth_date': '1990-05-17'})
        assert response.status_code == 303, index
    # Los intentos fallidos sí consumen cuota.
    invalid = {'csrf': token, 'name': 'Sin telefono', 'phone': '123', 'consent': 'yes', 'birth_date': '1990-05-17'}
    for _ in range(3):
        blocked = client.post('/p/gol-dorado', data=invalid)
        assert blocked.status_code == 400
    assert 'Demasiados intentos' not in blocked.get_data(as_text=True)
    # Al superar 100 fallos de la misma IP, la IP queda bloqueada.
    # La clave del contador es el hash SHA-256 de 'enroll:<ip>' (mismo contrato que el servicio).
    import hashlib
    import time
    with store.repo.transaction() as db:
        db.execute('INSERT OR REPLACE INTO auth_attempts VALUES(?,?,?)',
                   (hashlib.sha256(b'enroll:127.0.0.1').hexdigest(), 100, int(time.time())))
    blocked = client.post('/p/gol-dorado', data=invalid)
    assert blocked.status_code == 400
    assert 'Demasiados intentos' in blocked.get_data(as_text=True)




def test_customer_profile_post_is_throttled(platform):
    """El perfil público no se usa para martillar el servidor desde una sola IP."""
    app, store, bid = platform
    store.publish(bid)
    cid, _ = enroll(store, bid)
    card = store.card(bid, cid)
    client = app.test_client()
    with client.session_transaction() as session:
        session['card:' + bid] = cid
    token = csrf(client, '/p/gol-dorado/profile')
    data = {'csrf': token, 'name': card['name'], 'phone': card['phone'], 'email': card['email'] or ''}
    for _ in range(30):
        assert client.post('/p/gol-dorado/profile', data=data).status_code == 303
    blocked = client.post('/p/gol-dorado/profile', data=data)
    assert blocked.status_code == 400
    assert 'Demasiados intentos' in blocked.get_data(as_text=True)


def test_batch_cards_use_one_query_and_keep_tenant_isolation(platform, monkeypatch):
    """Seleccionar muchos clientes no debe convertir la revisión en una consulta por cliente."""
    app, store, bid = platform
    store.publish(bid)
    ids = [enroll(store, bid, number='54111234567' + str(index))[0] for index in range(3)]
    traces = []
    real_connect = sqlite3.connect

    def traced(*args, **kwargs):
        connection = real_connect(*args, **kwargs)
        connection.set_trace_callback(traces.append)
        return connection

    monkeypatch.setattr('sqlite3.connect', traced)
    cards = store.cards_by_ids(bid, list(reversed(ids)))
    assert [sql for sql in traces if 'FROM cards c' in sql] != []
    assert len([sql for sql in traces if 'FROM cards c' in sql]) == 1
    assert [card['id'] for card in cards] == list(reversed(ids))
    assert cards[0]['pending_rewards'] == store.card(bid, ids[-1])['pending_rewards']


def test_batch_cards_reject_clients_from_another_business(platform):
    app, store, bid = platform
    other = store.create_business('Otro', 'otro', 'otro@example.test', 'Another-Demo-2026!')
    store.publish(bid)
    store.publish(other)
    mine, _ = enroll(store, bid)
    theirs, _ = enroll(store, other)
    assert [card['id'] for card in store.cards_by_ids(bid, [mine])] == [mine]
    with pytest.raises(PlatformError, match='ya no está disponible'):
        store.cards_by_ids(bid, [mine, theirs])
    with pytest.raises(PlatformError, match='ya no está disponible'):
        store.cards_by_ids(bid, [mine, 'no-existe'])






def test_customer_without_session_is_sent_to_enrollment(platform):
    """Abrir el enlace del programa sin sesión lleva al alta, no a una pantalla de error."""
    app, store, bid = platform
    store.publish(bid)
    client = app.test_client()
    for path in ('/p/gol-dorado/card', '/p/gol-dorado/rewards', '/p/gol-dorado/profile', '/p/gol-dorado/card.png'):
        response = client.get(path)
        assert response.status_code == 302
        assert response.headers['Location'].endswith('/p/gol-dorado')
    # Las acciones (POST) también devuelven al alta sin dejar una sesión a medias.
    token = csrf(client, '/p/gol-dorado')
    response = client.post('/p/gol-dorado/wallet', data={'csrf': token})
    assert response.status_code == 303
    assert response.headers['Location'].endswith('/p/gol-dorado')
    # Una sesión con una tarjeta ya borrada vuelve al alta en lugar de mostrar un error.
    cid, _ = enroll(store, bid)
    with client.session_transaction() as session:
        session['card:' + bid] = cid
    store.delete_customer(bid, cid, actor(store, bid))
    response = client.get('/p/gol-dorado/card')
    assert response.status_code == 302
    assert response.headers['Location'].endswith('/p/gol-dorado')


def test_signed_in_user_does_not_see_the_login_form_again(platform):
    """Con sesión viva se sigue trabajando; no se vuelve a pedir la contraseña."""
    app, store, bid = platform
    client = app.test_client()
    assert client.get('/login').status_code == 200
    assert login(client).status_code == 303
    response = client.get('/login')
    assert response.status_code == 302
    assert response.headers['Location'].endswith('/business/')
    admin = app.test_client()
    assert login(admin, True).status_code == 303
    response = admin.get('/login')
    assert response.status_code == 302
    assert response.headers['Location'].endswith('/admin/')


def test_security_headers_deny_unused_browser_features(platform):
    """La web no usa cámara ni micrófono: el navegador no debe concederlos."""
    app, store, bid = platform
    client = app.test_client()
    response = client.get('/login')
    policy = response.headers['Permissions-Policy']
    assert 'camera=()' in policy and 'microphone=()' in policy and 'geolocation=()' in policy
    # HSTS solo se envía sobre HTTPS: en HTTP no sería válido.
    assert 'Strict-Transport-Security' not in response.headers
    secure = client.get('/login', base_url='https://reloyal.test')
    assert secure.headers['Strict-Transport-Security'] == 'max-age=31536000'
