"""Cartilla gráfica por objeto: recursos compartidos y aislamiento entre clientes."""
import io
import json
from unittest.mock import Mock

from PIL import Image

from services.card_art import render_progress_art
from tests.helpers import add_stamps
from tests.test_platform import login, platform
from tests.test_wallet_platform import setup, transport


def test_stamp_art_uses_business_logo_and_card_background(tmp_path):
    logo_path = tmp_path / ('a' * 32 + '.png')
    Image.new('RGBA', (80, 80), (200, 20, 30, 255)).save(logo_path)
    program = {'goal': 7, 'primary': '#123456', 'secondary': '#FFFFFF',
               'logo': '/media/' + logo_path.name}
    art = render_progress_art(program, 3, tmp_path, tmp_path)
    image = Image.open(io.BytesIO(art)).convert('RGB')
    assert image.size == (1032, 812)
    assert image.getpixel((0, 0)) == (18, 52, 86)
    # El logo rojo aparece en las posiciones obtenidas, nunca una imagen por cliente.
    pixels = list(image.get_flattened_data()) if hasattr(image, 'get_flattened_data') else list(image.getdata())
    assert any(pixel[0] > 120 and pixel[0] > pixel[1] * 2 and pixel[0] > pixel[2] * 2
               for pixel in pixels)
    assert render_progress_art(program, 3, tmp_path, tmp_path) == art
    assert render_progress_art(program, 4, tmp_path, tmp_path) != art


def test_two_clients_have_independent_stamp_urls_and_object_ids(setup, transport):
    store, sync, bid, first, actor = setup
    second, _ = store.enroll(bid, {'name': 'Otro cliente', 'phone': '541112349999', 'consent': 'yes', 'birth_date': '1990-05-17'})
    store.config.public_base = 'https://loyalty.example.test'
    store.config.test_tools = True
    assert sync.sync(bid, first) and sync.sync(bid, second)
    add_stamps(store, bid, first, actor, 3)
    assert sync.sync(bid, first)
    one, two = store.card(bid, first), store.card(bid, second)
    first_object = transport.resources['loyaltyObject/' + one['object_id']]
    second_object = transport.resources['loyaltyObject/' + two['object_id']]
    first_url = first_object['heroImage']['sourceUri']['uri']
    second_url = second_object['heroImage']['sourceUri']['uri']
    assert first_url.split('?')[0].endswith('/3.png') and second_url.split('?')[0].endswith('/0.png')
    assert first_url != second_url and one['object_id'] != two['object_id']
    assert second_object['loyaltyPoints']['balance']['string'] == '0/7'
    assert first_object['secondaryLoyaltyPoints'] is None
    # Actualizar el primero no toca la imagen, QR, saldo ni identidad del segundo.
    assert sync.sync(bid, first)
    assert transport.resources['loyaltyObject/' + two['object_id']] == second_object


def test_retired_stamp_toggle_cannot_hide_progress_and_keeps_the_object(setup, transport):
    store, sync, bid, cid, actor = setup
    store.config.public_base = 'https://loyalty.example.test'
    assert sync.sync(bid, cid)
    object_id = store.card(bid, cid)['object_id']
    program = store.program(bid)
    program['stamps_enabled'] = False
    store.save_program(bid, program)
    store.publish(bid)
    assert sync.sync(bid, cid)
    card = store.card(bid, cid)
    body = transport.resources['loyaltyObject/' + object_id]
    assert card['object_id'] == object_id and card['stamps'] == 0
    assert body['heroImage']['sourceUri']['uri'].split('?')[0].endswith('/0.png')
    assert body['loyaltyPoints']['balance']['string'] == '0/7' and store.program(bid)['stamps_enabled'] is True
    assert body['barcode']['value'] == cid


def test_stamp_preview_is_tenant_scoped_and_customer_art_is_session_bound(platform, monkeypatch):
    app, store, bid = platform
    store.publish(bid)
    client = app.test_client()
    login(client)
    assert client.get('/business/art/preview/0.png').status_code == 200
    assert client.get('/business/art/preview/31.png').status_code == 404
    cid, _ = store.enroll(bid, {'name': 'Cliente', 'phone': '541112345678', 'consent': 'yes', 'birth_date': '1990-05-17'})
    other = app.test_client()
    other.get('/p/gol-dorado')
    assert other.get('/p/gol-dorado/art/stamps/0.png').status_code == 404
    with client.session_transaction() as session:
        session['card:' + bid] = cid
    assert client.get('/p/gol-dorado/art/stamps/0.png').status_code == 200
    assert client.get('/p/gol-dorado/art/stamps/1.png').status_code == 404


def test_public_program_art_is_served_without_session(platform):
    """La página de alta muestra el arte del programa: la imagen existe y no expone datos del cliente."""
    import re
    app, store, bid = platform
    store.publish(bid)
    client = app.test_client()
    html = client.get('/p/gol-dorado').get_data(as_text=True)
    sources = re.findall(r'class="stamp-art" src="([^"]+)"', html)
    assert sources, 'la página de alta debe mostrar el arte del programa'
    for source in sources:
        art = client.get(source)
        assert art.status_code == 200, source
        assert art.mimetype == 'image/png'
        assert art.headers['Cache-Control'].startswith('public')
        # El arte es el diseño del programa: ningún dato del titular aparece en la imagen.
        assert b'Cliente' not in art.data
    # El saldo fuera del programa no existe.
    assert client.get('/art/program/gol-dorado/31.png').status_code == 404
    # Un local sin programa publicado no expone arte.
    store.create_business('Otro', 'otro', 'otro@example.test', 'Another-Demo-2026!')
    assert client.get('/art/program/otro/0.png').status_code == 404
    # El arte ligado a la sesión del cliente sigue siendo el suyo y exige su saldo exacto.
    cid, _ = store.enroll(bid, {'name': 'Cliente', 'phone': '541112345678', 'consent': 'yes', 'birth_date': '1990-05-17'})
    with client.session_transaction() as session:
        session['card:' + bid] = cid
    card = client.get('/p/gol-dorado/card').get_data(as_text=True)
    assert '/art/stamps/0.png' in card
    assert client.get('/p/gol-dorado/art/stamps/0.png').status_code == 200
    assert client.get('/p/gol-dorado/art/stamps/1.png').status_code == 404
