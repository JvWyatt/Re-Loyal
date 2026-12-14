"""Fidelidad editor ↔ Wallet: plantilla, propagación a tarjetas emitidas, progreso, iconos y Apple."""
import io
import json

import pytest
from PIL import Image

from domain.program import (PlatformError, default_program, progress_field, progress_style,
                            validate_program)
from services import apple_wallet
from services.card_art import cached_progress_art, render_progress_art
from services.wallet_design import MAPPER_VERSION, template
from tests.test_platform import login, platform, post  # noqa: F401
from tests.test_wallet_platform import setup, transport  # noqa: F401


def class_of(transport):
    return transport.resources[next(k for k in transport.resources if k.startswith('loyaltyClass/'))]


def test_template_shows_only_holder_and_balance_in_one_row(setup, transport):
    store, sync, bid, cid, _ = setup
    assert sync.sync(bid, cid)
    rows = class_of(transport)['classTemplateInfo']['cardTemplateOverride']['cardRowTemplateInfos']
    assert len(rows) == 1 and set(rows[0]) == {'twoItems'}
    text = json.dumps(rows)
    assert 'accountName' in text and 'loyaltyPoints.balance' in text and 'accountId' not in text
    row = rows[0]['twoItems']
    # Distribución fija: titular a la izquierda, progreso a la derecha.
    assert 'accountName' in json.dumps(row['startItem']) and 'balance' in json.dumps(row['endItem'])
    assert template() == class_of(transport)['classTemplateInfo']


def test_issued_cards_receive_the_new_template_without_reissuing(setup, transport):
    store, sync, bid, cid, _ = setup
    assert sync.sync(bid, cid)
    card = store.card(bid, cid)
    # Simula una tarjeta emitida con la versión anterior: sin huella de mapper.
    with store.repo.transaction() as db:
        db.execute("UPDATE programs SET wallet_digest=''")
        db.execute("UPDATE cards SET wallet_state='ready'")
    old_object = dict(transport.resources['loyaltyObject/' + card['object_id']])
    transport.resources['loyaltyObject/' + card['object_id']]['barcode']['alternateText'] = 'Tarjeta de fidelización'
    # El camino real: arrancar el worker (no llamar a mano a la sincronización).
    import threading
    from services.wallet_worker import WalletWorker
    stop = threading.Event()
    worker = WalletWorker(store, sync=sync)
    original = worker.run_once

    def run_once(**kwargs):
        worked = original(**kwargs)
        if not worked:
            stop.set()
        return worked

    worker.run_once = run_once
    worker.run(stop)
    assert sync.queue_stale_programs() == 0  # ya al día: no se repiten trabajos
    with store.repo.read() as db:
        assert db.execute('SELECT wallet_digest FROM programs').fetchone()[0].startswith(f'{MAPPER_VERSION}:')
    refreshed = transport.resources['loyaltyObject/' + card['object_id']]
    assert refreshed['id'] == old_object['id'] and refreshed['accountId'] == card['id']
    assert refreshed['barcode']['value'] == card['id'] and refreshed['barcode']['alternateText'] == card['id']
    assert store.card(bid, cid)['object_id'] == card['object_id']


def test_design_change_gets_a_new_hero_url_and_fresh_art(setup, transport):
    store, sync, bid, cid, _ = setup
    store.config.asset_base = 'https://assets.example.test'
    assert sync.sync(bid, cid)
    oid = store.card(bid, cid)['object_id']
    first = transport.resources['loyaltyObject/' + oid]['heroImage']['sourceUri']['uri']
    program = store.program(bid)
    program.update(primary='#7A1F3D', progress_style='bar')
    store.save_program(bid, program)
    store.publish(bid)
    assert sync.sync(bid, cid, force_program=True)
    second = transport.resources['loyaltyObject/' + oid]['heroImage']['sourceUri']['uri']
    assert first != second and second.split('?')[0] == first.split('?')[0] and '?r=' in second


def test_progress_bar_and_icon_render_for_google_and_apple():
    program = dict(default_program(), logo='/assets/none.png', primary='#102030')
    sizes = {}
    for style in ('stamps', 'bar'):
        for target in ('google', 'apple'):
            art = render_progress_art(dict(program, progress_style=style), 3, '.', '.', target=target)
            sizes[(target, style)] = Image.open(io.BytesIO(art)).size
    assert sizes[('google', 'stamps')] == sizes[('google', 'bar')] == (1032, 812)
    assert sizes[('apple', 'stamps')] == sizes[('apple', 'bar')] == (1125, 432)
    bar = lambda n: render_progress_art(dict(program, progress_style='bar'), n, '.', '.')
    assert bar(2) != bar(3)


def test_program_validation_for_style_icon_and_apple():
    base = dict(default_program(), progress_style='bar', stamp_icon='/media/' + 'a' * 32 + '.png',
                apple={'logo_text': 'Gol', 'strip': False})
    clean = validate_program(base)
    assert clean['progress_style'] == 'bar' and clean['apple'] == {'logo_text': 'Gol', 'strip': False}
    for bad in ({'progress_style': 'otro'}, {'stamp_icon': 'https://x.test/a.png'},
                {'apple': {'logo_text': 'x' * 31}}, {'apple': {'strip': 'si'}}):
        with pytest.raises(PlatformError):
            validate_program({**base, **bad})
    assert validate_program(dict(default_program()))['progress_style'] == 'stamps'


def test_apple_pass_follows_passkit_structure_and_stays_disabled():
    program = default_program()
    card = {'name': 'Ana', 'id': 'c' * 32, 'stamps': 2, 'goal': 7, 'redeemed': 0}
    body = apple_wallet.pass_json(program, card)
    store_card = body['storeCard']
    assert body['formatVersion'] == 1 and set(store_card) >= {'secondaryFields', 'auxiliaryFields'} and 'headerFields' not in store_card
    holder, progress = store_card['secondaryFields']
    assert holder['value'] == 'Ana' and progress == {'key': 'progress', 'label': 'SELLOS', 'value': '2/7',
                                                     'textAlignment': 'PKTextAlignmentRight'}
    assert body['barcodes'][0]['format'] == 'PKBarcodeFormatQR' and body['barcodes'][0]['message'] == card['id']
    assert body['barcodes'][0]['altText'] == card['id']
    assert apple_wallet.readiness({})['ready'] is False and len(apple_wallet.readiness({})['missing']) == 5
    with pytest.raises(apple_wallet.AppleWalletDisabled):
        apple_wallet.build_pkpass(body)


def test_editor_offers_only_google_and_apple_and_saves_apple_settings(platform):
    app, store, bid = platform
    client = app.test_client()
    login(client)
    html = client.get('/business/program').get_data(as_text=True)
    assert 'data-preview-mode-button="google"' in html and 'data-preview-mode-button="apple"' in html
    assert 'data-preview-mode-button="web"' not in html and 'web-extras' not in html
    assert 'apple-add' in html and 'disabled aria-disabled="true"' in html
    assert 'name="progress_style"' in html and 'data-icon-tool' in html
    data = dict(store.program(bid), apple_logo_text='Gol Club', progress_style='bar', stamps_enabled='yes')
    data.pop('apple', None)
    assert post(client, '/business/program', data).status_code == 303
    saved = store.program(bid)
    assert saved['apple']['logo_text'] == 'Gol Club' and saved['progress_style'] == 'bar'
    store.publish(bid)
    customer = app.test_client()
    assert post(customer, '/p/gol-dorado', {'name': 'Ana', 'phone': '541199991111', 'consent': 'yes', 'birth_date': '1990-05-17'}).status_code == 303
    assert customer.get('/p/gol-dorado/apple.pkpass').status_code == 503
    card_html = customer.get('/p/gol-dorado/card').get_data(as_text=True)
    assert 'Apple' not in card_html and 'wallet-details' not in card_html  # sin Apple ni detalles en la tarjeta web
    assert 'Titular' in card_html and 'Completado' in card_html and '0 %' in card_html


def test_icon_proxy_validates_input_and_requires_business(platform):
    app, store, bid = platform
    anonymous = app.test_client()
    assert anonymous.get('/business/icons/search?q=ball').status_code == 302
    client = app.test_client()
    login(client)
    assert client.get('/business/icons/search?q=a').get_json() == {'icons': []}
    assert client.get('/business/icons/svg/evil/..%2f..%2fx.svg').status_code == 404
    assert client.get('/business/icons/svg/notaset/star.svg').status_code == 404
    art = client.get('/business/art/preview/2.png?style=bar&primary=%23112233&icon=')
    assert art.status_code == 200 and Image.open(io.BytesIO(art.data)).size == (1032, 812)
    assert client.get('/business/art/preview/2.png?style=zz').status_code == 404
    assert client.get('/business/art/preview/2.png?icon=/media/' + 'b' * 32 + '.png').status_code == 404


@pytest.mark.parametrize('goal,stamps,style,label,value', [
    (7, 0, 'stamps', 'Sellos', '0/7'), (7, 7, 'stamps', 'Sellos', '7/7'), (8, 1, 'stamps', 'Sellos', '1/8'), (9, 1, 'stamps', 'Completado', '11 %'),
    (8, 0, 'bar', 'Completado', '0 %'), (8, 2, 'bar', 'Completado', '25 %'), (8, 8, 'bar', 'Completado', '100 %'),
    (12, 0, 'stamps', 'Completado', '0 %'), (12, 6, 'stamps', 'Completado', '50 %')])
def test_progress_field_and_automatic_bar_above_eight(goal, stamps, style, label, value):
    program = dict(default_program(), progress_style=style, goal=goal)
    card = {'goal': goal, 'stamps': stamps}
    assert progress_field(program, card) == (label, value)
    assert progress_style(program, goal) == ('bar' if goal > 8 or style == 'bar' else 'stamps')


def test_same_design_and_state_reuse_one_cached_image(tmp_path):
    program = dict(default_program(), logo='/assets/none.png')
    uploads = tmp_path / 'uploads'
    first = cached_progress_art(program, 2, tmp_path, uploads)
    assert cached_progress_art(dict(program, name='otro nombre'), 2, tmp_path, uploads) == first
    assert len(list((tmp_path / 'art-cache').glob('*.png'))) == 1
    cached_progress_art(program, 3, tmp_path, uploads)
    cached_progress_art(dict(program, primary='#000000'), 2, tmp_path, uploads)
    assert len(list((tmp_path / 'art-cache').glob('*.png'))) == 3
