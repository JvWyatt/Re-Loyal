"""Cartilla: sellos que llenan el círculo, máximo 8, sello final especial, imágenes y premio como título."""
import io
import json

import pytest
from PIL import Image, ImageDraw

from domain.program import PlatformError, default_program, progress_field, progress_style, validate_program
from services.card_art import cached_progress_art, fit_grid, render_progress_art, stamp_disc, classify, star_mark
from tests.test_platform import csrf, login, platform, post  # noqa: F401
from tests.test_wallet_platform import setup, transport  # noqa: F401

GOLD = (242, 183, 5)


def slots(goal, width=1032, height=812):
    """Centro y radio de cada espacio, con la misma disposición que el dibujo."""
    cols, rows, cell = fit_grid(goal, width, height)
    gap = int(cell * .22)
    start_y = (height - (rows * cell + (rows - 1) * gap)) // 2
    result = []
    for index in range(goal):
        row, column = divmod(index, cols)
        in_row = cols if row < rows - 1 else goal - cols * (rows - 1)
        x = (width - (in_row * cell + (in_row - 1) * gap)) // 2 + column * (cell + gap)
        y = start_y + row * (cell + gap)
        result.append((x + cell // 2, y + cell // 2, cell // 2))
    return result


def icon_file(folder, name, color=(255, 255, 255, 255), square_photo=False):
    folder.mkdir(parents=True, exist_ok=True)
    image = Image.new('RGBA', (300, 300), (0, 0, 0, 0))
    if square_photo:
        image = Image.new('RGBA', (400, 300), (200, 30, 30, 255))
    else:
        ImageDraw.Draw(image).rectangle((110, 60, 190, 240), fill=color)
    image.save(folder / (name * 32 + '.png'))
    return '/media/' + name * 32 + '.png'


def art(program, balance, folder):
    return Image.open(io.BytesIO(render_progress_art(program, balance, folder, folder))).convert('RGB')


@pytest.mark.parametrize('earned', [False, True])
def test_every_slot_is_filled_up_to_its_contour(tmp_path, earned):
    program = dict(default_program(), primary='#102030', logo='/media/none.png')
    program['stamp_icon'] = icon_file(tmp_path, 'a', square_photo=True)
    image = art(program, 7 if earned else 0, tmp_path)
    background = (16, 32, 48)
    for cx, cy, radius in slots(7):
        # Justo dentro del contorno, en los cuatro lados y en diagonal, nunca asoma el fondo.
        inner = radius - 3
        for dx, dy in ((inner, 0), (-inner, 0), (0, inner), (0, -inner), (int(inner * .7), int(inner * .7))):
            pixel = image.getpixel((cx + dx, cy + dy))
            assert sum(abs(a - b) for a, b in zip(pixel, background)) > 60, (cx, cy, dx, dy, pixel)
        assert image.getpixel((cx + radius + 4, cy)) == background  # y fuera del círculo no se pinta


def test_images_are_cropped_not_deformed_and_glyphs_sit_on_a_full_disc():
    photo, kind = classify(Image.new('RGBA', (400, 400), (200, 30, 30, 255)))
    assert kind == 'full'
    glyph, kind = classify(star_mark())
    assert kind == 'mono' and abs(glyph.width / glyph.height - 1.05) < .1
    disc = stamp_disc(glyph, 'mono', 200, earned=True, ink=(255, 255, 255, 255), background=(10, 20, 30, 255), muted=(120, 120, 120))
    assert disc.getpixel((100, 4))[3] > 200 and disc.getpixel((100, 4))[:3] == (255, 255, 255)
    assert disc.getpixel((1, 1))[3] == 0
    assert disc.getpixel((100, 100))[:3] == (10, 20, 30)  # el icono toma el color de la tarjeta


def test_special_final_stamp_only_changes_the_last_slot(tmp_path):
    base = dict(default_program(), primary='#102030', logo=icon_file(tmp_path, 'a', square_photo=True))
    special = dict(base, final_special=True)
    for balance in (0, 7):
        normal, distinct = art(base, balance, tmp_path), art(special, balance, tmp_path)
        for index, (cx, cy, radius) in enumerate(slots(7)):
            box = (cx - radius, cy - radius, cx + radius, cy + radius)
            assert (normal.crop(box).tobytes() != distinct.crop(box).tobytes()) == (index == 6)
        cx, cy, radius = slots(7)[6]
        assert distinct.getpixel((cx + radius - 4, cy)) == GOLD  # anillo que lo distingue
    own = dict(special, final_icon=icon_file(tmp_path, 'b', color=(0, 200, 0, 255)))
    assert art(own, 7, tmp_path).tobytes() != art(special, 7, tmp_path).tobytes()
    # Desactivado, la imagen final elegida no se usa.
    assert art(dict(own, final_special=False), 7, tmp_path).tobytes() == art(base, 7, tmp_path).tobytes()


def test_cache_distinguishes_final_stamp_settings(tmp_path):
    uploads = tmp_path / 'uploads'
    program = dict(default_program(), logo='/media/none.png')
    for variant in (program, dict(program, final_special=True),
                    dict(program, final_special=True, final_icon=icon_file(uploads, 'c'))):
        cached_progress_art(variant, 3, tmp_path, uploads)
    assert len(list((tmp_path / 'art-cache').glob('*.png'))) == 3


def test_cartilla_is_limited_to_eight_in_the_backend():
    for goal in (1, 8):
        assert validate_program(dict(default_program(), goal=goal))['progress_style'] == 'stamps'
    for goal in (9, 30):
        with pytest.raises(PlatformError, match='de 1 a 8'):
            validate_program(dict(default_program(), goal=goal))
        assert validate_program(dict(default_program(), goal=goal, progress_style='bar'))['goal'] == goal
        # Datos antiguos guardados: no rompen el editor, pasan a barra.
        stored = validate_program(dict(default_program(), goal=goal), strict=False)
        assert stored['progress_style'] == 'bar' and progress_style(stored) == 'bar'
    for bad in ({'final_special': 'yes'}, {'final_icon': 'https://x.test/a.png'}):
        with pytest.raises(PlatformError):
            validate_program(dict(default_program(), **bad))
    assert validate_program(default_program())['final_special'] is False


def test_editor_saves_recovers_and_publishes_the_stamp_configuration(platform):
    app, store, bid = platform
    client = app.test_client()
    login(client)
    token = csrf(client)
    upload = io.BytesIO()
    Image.new('RGBA', (64, 64), (0, 0, 0, 255)).save(upload, 'PNG')
    def subir():
        return client.post('/business/upload', data={'csrf': token, 'purpose': 'stamp_icon',
                           'image': (io.BytesIO(upload.getvalue()), 's.png')}, headers={'Accept': 'application/json'}).get_json()['url']
    normal, final = subir(), subir()
    data = dict(store.program(bid), reward='Café gratis', goal=8, progress_style='stamps',
                final_special='yes', stamp_icon=normal, final_icon=final)
    data.pop('apple', None)
    assert post(client, '/business/program', data).status_code == 303
    saved = store.program(bid)
    assert (saved['reward'], saved['goal'], saved['final_special'], saved['stamp_icon'], saved['final_icon']) == \
        ('Café gratis', 8, True, normal, final)
    html = client.get('/business/program').get_data(as_text=True)
    assert 'name="final_special" value="yes" data-final-toggle checked' in html
    assert f'name="final_icon" value="{final}"' in html and 'max="8"' in html
    assert 'name="reward"' in html and html.count('name="reward"') == 1
    assert 'data-stamps-toggle' not in html and 'Usar imagen promocional' not in html
    assert post(client, '/business/program', dict(data, goal=9)).status_code == 400
    assert store.program(bid)['goal'] == 8
    preview = client.get(f'/business/art/preview/2.png?special=1&final={final}&icon={normal}&goal=8&style=stamps')
    assert preview.status_code == 200
    assert client.get('/business/art/preview/2.png?final=/media/' + 'f' * 32 + '.png').status_code == 404


def test_google_gets_the_reward_as_title_and_the_final_stamp_art(setup, transport):
    store, sync, bid, cid, actor = setup
    store.config.public_base = 'https://loyalty.example.test'
    program = dict(store.program(bid), reward='Café gratis', final_special=True)
    store.save_program(bid, program)
    store.publish(bid)
    assert sync.sync(bid, cid)
    clase = next(v for k, v in transport.resources.items() if k.startswith('loyaltyClass/'))
    assert clase['programName'] == 'Café gratis' and clase['issuerName'] == program['business']
    card = store.card(bid, cid)
    first = transport.resources['loyaltyObject/' + card['object_id']]['heroImage']['sourceUri']['uri']
    store.movement(bid, cid, 'stamp', actor)
    assert sync.sync(bid, cid)
    second = transport.resources['loyaltyObject/' + card['object_id']]['heroImage']['sourceUri']['uri']
    assert first != second and second.split('?')[0].endswith('/1.png')
    assert store.program(bid, True)['final_special'] is True




def test_suggested_icons_ship_with_the_app_and_searched_ones_are_cached(platform, monkeypatch):
    import re
    from pathlib import Path
    app, store, bid = platform
    client = app.test_client()
    login(client)
    script = client.get('/static/js/platform.js').get_data(as_text=True)
    block = script.split('const suggested = [', 1)[1].split('];', 1)[0]
    names = re.findall(r"'mdi:([a-z0-9-]+)'", block)
    assert len(names) == 20
    for name in names:
        response = client.get(f'/static/vendor/sellos/{name}.svg')
        assert response.status_code == 200 and b'<svg' in response.data and b'<script' not in response.data

    class Reply:
        ok, status_code, content = True, 200, b'<svg xmlns="http://www.w3.org/2000/svg"/>'

    calls = []
    monkeypatch.setattr('requests.get', lambda *a, **k: calls.append(a) or Reply())
    assert client.get('/business/icons/svg/mdi/rocket.svg').status_code == 200
    assert client.get('/business/icons/svg/mdi/rocket.svg').status_code == 200
    assert len(calls) == 1
    Reply.ok, Reply.status_code = False, 429
    assert client.get('/business/icons/svg/mdi/otro.svg').status_code == 429
