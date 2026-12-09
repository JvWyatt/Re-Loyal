"""Validación compartida del editor y reglas de publicación."""
import re
from datetime import date
from urllib.parse import urlparse

ASSETS = frozenset({'gol_dorado_logo.png', 'gol_dorado_sello_vacio.png',
                    'gol_dorado_sello_normal.png', 'gol_dorado_sello_final.png'})

# Contenido mínimo por defecto en la tarjeta; el resto es opcional.
DEFAULT_VISIBLE = ()


class PlatformError(ValueError):
    pass


class EnrollmentConflict(PlatformError):
    pass


def contrast_color(background):
    rgb = [int(background[i:i+2], 16) / 255 for i in (1, 3, 5)]
    linear = [c / 12.92 if c <= .04045 else ((c + .055) / 1.055) ** 2.4 for c in rgb]
    luminance = sum(c * w for c, w in zip(linear, (.2126, .7152, .0722)))
    return '#FFFFFF' if 1.05 / (luminance + .05) >= (luminance + .05) / .05 else '#000000'


def information_fields(data):
    """Hasta tres textos de detalles; no son código ni campos calculados editables."""
    allowed = ('reward', 'status', 'remaining', 'description', 'conditions')
    chosen = data.get('visible_fields', list(DEFAULT_VISIBLE))
    if not isinstance(chosen, list) or len(chosen) > 5 or any(k not in allowed for k in chosen):
        raise PlatformError('Campos visibles inválidos.')
    custom = data.get('custom_fields', [])
    if not isinstance(custom, list) or len(custom) > 3:
        raise PlatformError('Puedes añadir hasta tres campos informativos.')
    result = []
    for field in custom:
        if not isinstance(field, dict):
            raise PlatformError('Campo informativo inválido.')
        field_type = field.get('type', 'text')
        if field_type not in ('text', 'date', 'quantity'):
            raise PlatformError('Tipo de campo informativo inválido.')
        label = text(field.get('label'), 'Título del campo', 30)
        value = text(field.get('value'), 'Contenido del campo', 300)
        if field_type == 'date':
            if not re.fullmatch(r'[0-9]{4}-[0-9]{2}-[0-9]{2}', value):
                raise PlatformError('Contenido del campo: usa una fecha en formato YYYY-MM-DD.')
            try:
                value = date.fromisoformat(value).isoformat()
            except ValueError:
                raise PlatformError('Contenido del campo: introduce una fecha real.') from None
        elif field_type == 'quantity' and not re.fullmatch(r'[0-9]{1,9}(?:\.[0-9]{1,2})?', value):
            raise PlatformError('Contenido del campo: usa una cantidad no negativa con hasta 9 enteros y 2 decimales.')
        result.append({'label': label, 'value': value, 'type': field_type})
    return list(dict.fromkeys(chosen)), result


def class_modules(program):
    visible = program.get('visible_fields', list(DEFAULT_VISIBLE))
    # Las condiciones varían por ciclo: nunca se publican en la clase compartida.
    modules = [{'id': 'description', 'header': 'Programa', 'body': program['description']}
               ] if 'description' in visible else []
    modules.extend({'id': f'custom_{i}', 'header': field['label'], 'body': field['value']}
                   for i, field in enumerate(program.get('custom_fields', [])))
    return modules


def card_modules(program, card):
    visible = program.get('visible_fields', list(DEFAULT_VISIBLE))
    state = 'Recompensa entregada' if card['redeemed'] else ('Recompensa disponible' if card['stamps'] >= card['goal'] else 'En progreso')
    return [{'id': key, 'header': title, 'body': value} for key, title, value in (
        ('reward', 'Recompensa', program['reward']), ('status', 'Estado', state),
        ('remaining', 'Sellos restantes', str(max(0, card['goal'] - card['stamps']))),
        ('conditions', 'Condiciones', program['conditions'])) if key in visible]


def text(value, label, limit=200):
    if not isinstance(value, str):
        raise PlatformError(f'{label}: texto inválido.')
    value = value.strip()
    if not value or len(value) > limit or any(ord(c) < 32 for c in value):
        raise PlatformError(f'{label}: obligatorio, máximo {limit} caracteres.')
    return value


def phone(value):
    value = (value or '').strip()
    if not re.fullmatch(r'\+?[0-9 ()-]{8,25}', value):
        raise PlatformError('Introduce un teléfono con código de país y 8 a 15 dígitos.')
    digits = re.sub(r'\D', '', value)
    if not 8 <= len(digits) <= 15:
        raise PlatformError('El teléfono debe contener entre 8 y 15 dígitos.')
    return digits


def email_address(value):
    """Correo opcional: vacío permitido; nunca se usa para enviar todavía."""
    value = (value or '').strip()
    if not value:
        return ''
    if len(value) > 254 or not re.fullmatch(r'[^@\s]+@[^@\s]+\.[^@\s]+', value):
        raise PlatformError('Introduce un correo electrónico válido o déjalo vacío.')
    return value


def image_url(value, required=False):
    value = (value or '').strip()
    if not value and not required:
        return ''
    if re.fullmatch(r'/media/[a-f0-9]{32}\.png', value):
        return value
    if re.fullmatch(r'/assets/gol_dorado_(logo|sello_vacio|sello_normal|sello_final)\.png', value):
        return value
    parsed = urlparse(value)
    if (len(value) > 1000 or parsed.scheme != 'https' or not parsed.hostname
            or parsed.username or parsed.password or any(c.isspace() for c in value)):
        raise PlatformError('Imagen: usa una imagen subida o una URL HTTPS pública.')
    return value


def validate_program(data):
    result = {k: text(data.get(k, ''), label, limit) for k, label, limit in (
        ('business', 'Negocio', 80), ('name', 'Programa', 80),
        ('description', 'Descripción', 500), ('reward', 'Recompensa', 200),
        ('conditions', 'Condiciones', 1000))}
    try:
        result['goal'] = int(data.get('goal', 0))
    except (ValueError, TypeError):
        raise PlatformError('Meta inválida.') from None
    if not 1 <= result['goal'] <= 30:
        raise PlatformError('La meta debe ser de 1 a 30 sellos.')
    for key in ('primary', 'secondary'):
        value = data.get(key, contrast_color(result['primary']) if key == 'secondary' else '')
        if not re.fullmatch(r'#[A-Fa-f0-9]{6}', value):
            raise PlatformError('Usa colores #RRGGBB.')
        result[key] = value.upper()
    for key in ('logo', 'empty', 'stamp', 'final', 'reward_image'):
        result[key] = image_url(data.get(key), required=(key == 'logo'))
    result['hero'] = image_url(data.get('hero'))
    result['front_layout'] = data.get('front_layout', 'balance_first')
    if result['front_layout'] not in ('balance_first', 'holder_first'):
        raise PlatformError('Distribución de tarjeta inválida.')
    stamps_enabled = data.get('stamps_enabled', True)
    if not isinstance(stamps_enabled, bool):
        raise PlatformError('Opción de sellos gráficos inválida.')
    result['stamps_enabled'] = stamps_enabled
    result['visible_fields'], result['custom_fields'] = information_fields(data)
    return result


def default_program(name='Gol Dorado', logo=''):
    return {'business': name, 'name': 'Club ' + name, 'goal': 7,
            'description': ('Un sello por cada día que alquiles una cancha.' if name == 'Gol Dorado'
                            else 'Un sello por cada día que nos visites.'),
            'reward': 'Una hora de cancha gratis' if name == 'Gol Dorado' else 'Una recompensa especial',
            'conditions': 'Máximo un sello al día. Canjea la recompensa antes de comenzar el siguiente ciclo.',
            'primary': '#183E37', 'secondary': '#D9E9B4',
            'logo': logo or '/assets/gol_dorado_logo.png',
            'empty': '', 'stamp': '', 'final': '', 'reward_image': '', 'stamps_enabled': True,
            'visible_fields': list(DEFAULT_VISIBLE), 'custom_fields': []}
