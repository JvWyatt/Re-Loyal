"""Validación y persistencia de los campos tipados del editor WYSIWYG."""
import json

import pytest

from domain.program import PlatformError, information_fields
from tests.test_platform import login, platform, post


def validated_field(field_type, value):
    _, fields = information_fields({'custom_fields': [
        {'label': 'Detalle', 'value': value, 'type': field_type}]})
    return fields[0]


def test_legacy_custom_field_defaults_to_text():
    _, fields = information_fields({'custom_fields': [
        {'label': ' Horario ', 'value': ' De 9 a 18 '}]})
    assert fields == [{'label': 'Horario', 'value': 'De 9 a 18', 'type': 'text'}]


@pytest.mark.parametrize('field_type,value,expected', [
    ('text', '1e3 y cualquier otro texto', '1e3 y cualquier otro texto'),
    ('date', '2028-02-29', '2028-02-29'),
    ('date', ' 2026-12-08 ', '2026-12-08'),
    ('quantity', '0', '0'),
    ('quantity', '10', '10'),
    ('quantity', '12.50', '12.50'),
    ('quantity', '999999999.99', '999999999.99'),
    ('quantity', ' 1.2 ', '1.2'),
])
def test_valid_custom_field_types(field_type, value, expected):
    assert validated_field(field_type, value) == {
        'label': 'Detalle', 'value': expected, 'type': field_type}


@pytest.mark.parametrize('field_type', ['datetime', 'TEXT', '', None, 1])
def test_unknown_custom_field_type_is_rejected(field_type):
    with pytest.raises(PlatformError):
        validated_field(field_type, 'Contenido')


@pytest.mark.parametrize('field_type,value', [
    ('date', ''),
    ('date', '2026-02-29'),
    ('date', '2026-02-30'),
    ('date', '2026-2-08'),
    ('date', '20261208'),
    ('date', '2026-13-01'),
    ('date', '2026-12-08T10:00:00'),
    ('quantity', ''),
    ('quantity', '-1'),
    ('quantity', '-0'),
    ('quantity', '+1'),
    ('quantity', '1e3'),
    ('quantity', 'NaN'),
    ('quantity', 'Infinity'),
    ('quantity', '.5'),
    ('quantity', '1.'),
    ('quantity', '1.234'),
    ('quantity', '1000000000'),
    ('quantity', '12,50'),
    ('quantity', '１２'),
    ('quantity', 12),
])
def test_invalid_date_and_quantity_values_are_rejected(field_type, value):
    with pytest.raises(PlatformError):
        validated_field(field_type, value)


def test_editor_post_persists_date_and_quantity_types_in_json(platform):
    app, store, bid = platform
    client = app.test_client()
    login(client)
    data = store.program(bid)
    data.update(
        field_label=['Vigencia', 'Cantidad', ''],
        field_value=['2028-02-29', '12.50', ''],
        field_type=['date', 'quantity', 'text'])

    assert post(client, '/business/program', data).status_code == 303

    expected = [
        {'label': 'Vigencia', 'value': '2028-02-29', 'type': 'date'},
        {'label': 'Cantidad', 'value': '12.50', 'type': 'quantity'}]
    assert store.program(bid)['custom_fields'] == expected
    with store.repo.read() as db:
        draft = json.loads(db.execute(
            'SELECT draft FROM programs WHERE business_id=?', (bid,)).fetchone()[0])
    assert draft['custom_fields'] == expected


def test_editor_post_legacy_fields_default_to_text_and_filter_empty_rows(platform):
    app, store, bid = platform
    client = app.test_client()
    login(client)
    data = store.program(bid)
    data.update(
        field_label=['Horario', '', ''],
        field_value=['De 9 a 18', '', ''])

    assert post(client, '/business/program', data).status_code == 303

    assert store.program(bid)['custom_fields'] == [
        {'label': 'Horario', 'value': 'De 9 a 18', 'type': 'text'}]


def test_editor_is_direct_card_and_details_not_separate_preview(platform):
    app, store, bid = platform
    client = app.test_client()
    login(client)
    html = client.get('/business/program').get_data(as_text=True)
    assert 'data-wysiwyg' in html and 'data-preview-container' not in html
    assert html.count('role="tabpanel"') == 2
    assert html.index('data-editor-card') < html.index('name="business"')
    assert 'aria-label="Reemplazar logotipo"' in html
    assert 'data-custom-template="date"' in html
    assert 'data-custom-template="quantity"' in html
    assert 'data-field-add="text"' in html
    assert '<label class="sr-only">' not in html
    assert 'name="stamps"' not in html and 'name="redeemed"' not in html
    assert 'id="panel-detalles"' in html
    # Los módulos opcionales existen ocultos hasta que se añaden; nunca son obligatorios por defecto.
    assert 'data-detail-module="conditions" hidden' in html and 'data-visible-toggle="conditions" checked' not in html
    # Lo que ya muestra la tarjeta (premio, estado, restantes, descripción) no se ofrece como detalle repetido.
    for key in ('description', 'reward', 'status', 'remaining'):
        assert f'data-detail-module="{key}"' not in html and f'data-module-add="{key}"' not in html


def test_hidden_optional_details_keep_their_text_on_save(platform):
    app, store, bid = platform
    client = app.test_client()
    login(client)
    original = store.program(bid)
    data = dict(original, visible_fields=[], custom_fields=[], stamps_enabled='yes')
    for key in ('description', 'reward', 'conditions'):
        data.pop(key, None)

    assert post(client, '/business/program', data).status_code == 303

    saved = store.program(bid)
    for key in ('description', 'reward', 'conditions'):
        assert saved[key] == original[key]
    assert saved['visible_fields'] == [] and saved['custom_fields'] == []
    assert saved['stamps_enabled'] is True
