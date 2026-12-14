"""Validación compartida del editor y reglas de publicación."""
import re
from datetime import date
from urllib.parse import urlparse

ASSETS = frozenset({'gol_dorado_logo.png', 'gol_dorado_sello_vacio.png',
                    'gol_dorado_sello_normal.png', 'gol_dorado_sello_final.png'})

# Contenido mínimo por defecto en la tarjeta; el resto es opcional.
DEFAULT_VISIBLE = ()


# Máximo de espacios de una cartilla; por encima solo existe la barra de progreso.
MAX_STAMP_ICONS = 8
# El premio es el título grande de Google Wallet, cuyo tamaño no se puede cambiar. A partir de 20
# caracteres Google advierte que puede recortarse en pantallas pequeñas.
MAX_REWARD = 20
# Código de muestra con la forma real (32 hex): el editor muestra bajo el QR exactamente lo que codifica.
SAMPLE_CODE = 'a1b2c3d4e5f64708a9b0c1d2e3f40516'


def progress_style(program, goal=None):
    """'stamps' o 'bar' efectivo: la elección del negocio, salvo que la meta supere el máximo."""
    goal = int(goal or program.get('goal') or 0)
    if goal > MAX_STAMP_ICONS:
        return 'bar'
    style = program.get('progress_style', 'stamps')
    return style if style in ('stamps', 'bar') else 'stamps'


def progress_field(program, card):
    """(etiqueta, valor) siempre como texto: así el cero no desaparece en Wallet."""
    goal = max(1, int(card['goal']))
    stamps = max(0, min(int(card['stamps'] or 0), goal))
    if progress_style(program, goal) == 'bar':
        return 'Completado', f'{(stamps * 100 + goal // 2) // goal} %'
    return 'Sellos', f'{stamps}/{goal}'


class PlatformError(ValueError):
    pass


class EnrollmentConflict(PlatformError):
    pass


def contrast_color(background):
    rgb = [int(background[i:i+2], 16) / 255 for i in (1, 3, 5)]
    linear = [c / 12.92 if c <= .04045 else ((c + .055) / 1.055) ** 2.4 for c in rgb]
    luminance = sum(c * w for c, w in zip(linear, (.2126, .7152, .0722)))
    return '#FFFFFF' if 1.05 / (luminance + .05) >= (luminance + .05) / .05 else '#000000'


# El premio (título), el estado y los sellos restantes ya se ven en la propia tarjeta, y la descripción
# se muestra al registrarse: no se repiten en los detalles de Wallet, que quedan para los mensajes.
DETAIL_MODULES = ('conditions',)
LEGACY_MODULES = ('reward', 'status', 'remaining', 'description')


def information_fields(data):
    """Detalles opcionales: las condiciones y hasta tres textos propios. No son código ni campos calculados."""
    chosen = data.get('visible_fields', list(DEFAULT_VISIBLE))
    if not isinstance(chosen, list) or len(chosen) > 5 or any(k not in DETAIL_MODULES + LEGACY_MODULES for k in chosen):
        raise PlatformError('Campos visibles inválidos.')
    chosen = [k for k in chosen if k in DETAIL_MODULES]  # los módulos duplicados se ignoran sin error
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
    """Solo textos propios del negocio; la descripción del programa no se repite en la tarjeta."""
    return [{'id': f'custom_{i}', 'header': field['label'], 'body': field['value']}
            for i, field in enumerate(program.get('custom_fields', []))]


def card_modules(program, card):
    visible = program.get('visible_fields', list(DEFAULT_VISIBLE))
    return [{'id': 'conditions', 'header': 'Condiciones', 'body': program['conditions']}] if 'conditions' in visible else []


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


def birth_date(value, required=True):
    """Fecha de nacimiento ISO (YYYY-MM-DD). Solo sirve para cumpleaños y recuperación."""
    value = (value or '').strip()
    if not value:
        if required:
            raise PlatformError('Introduce tu fecha de nacimiento.')
        return ''
    try:
        parsed = date.fromisoformat(value)
    except ValueError:
        raise PlatformError('Fecha de nacimiento inválida.') from None
    if not date(1900, 1, 1) <= parsed <= date.today():
        raise PlatformError('Fecha de nacimiento inválida.')
    return parsed.isoformat()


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


def apple_settings(raw):
    """Ajustes propios de Apple Wallet (PassKit). El resto del diseño es el mismo que el de Google."""
    raw = raw if isinstance(raw, dict) else {}
    logo_text = str(raw.get('logo_text') or '').strip()
    if len(logo_text) > 30 or any(ord(c) < 32 for c in logo_text):
        raise PlatformError('Texto del logotipo de Apple: máximo 30 caracteres.')
    strip = raw.get('strip', True)
    if not isinstance(strip, bool):
        raise PlatformError('Opción de imagen de franja inválida.')
    return {'logo_text': logo_text, 'strip': strip}


def valid_until(value):
    """Fecha de caducidad opcional (YYYY-MM-DD). Vacío = programa de duración indefinida."""
    value = (value or '').strip() if isinstance(value, str) or value is None else None
    if value is None:
        raise PlatformError('Vigencia inválida.')
    if not value:
        return ''
    try:
        return date.fromisoformat(value).isoformat()
    except ValueError:
        raise PlatformError('Vigencia: introduce una fecha válida.') from None


def program_expired(program, today=None):
    end = program.get('valid_until') or ''
    return bool(end) and end < (today or date.today()).isoformat()


def validate_program(data, *, strict=True):
    """`strict` valida lo que envía el comercio. Con `strict=False` (datos ya guardados) una cartilla
    antigua con más de 8 sellos se convierte en barra en lugar de bloquear el editor."""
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
    if strict and len(result['reward']) > MAX_REWARD:
        raise PlatformError(f'El premio admite hasta {MAX_REWARD} caracteres.')
    # Solo hay dos modalidades (cartilla o barra) y la imagen de progreso siempre se muestra:
    # el interruptor de sellos gráficos y la imagen promocional que la sustituía se retiraron.
    result['stamps_enabled'] = True
    result['hero'] = ''
    style = data.get('progress_style', 'stamps')
    if style not in ('stamps', 'bar'):
        raise PlatformError('Estilo de progreso inválido.')
    if style == 'stamps' and result['goal'] > MAX_STAMP_ICONS:
        if strict:
            raise PlatformError(f'La cartilla admite de 1 a {MAX_STAMP_ICONS} sellos. '
                                'Para más sellos usa la barra de progreso.')
        style = 'bar'
    result['progress_style'] = style
    for key, label in (('stamp_icon', 'Imagen del sello'), ('final_icon', 'Imagen del sello final')):
        value = (data.get(key) or '').strip()
        if value and not re.fullmatch(r'/media/[a-f0-9]{32}\.png', value):
            raise PlatformError(f'{label} inválida.')
        result[key] = value
    special = data.get('final_special', False)
    if not isinstance(special, bool):
        raise PlatformError('Opción de sello final inválida.')
    result['final_special'] = special
    result['valid_until'] = valid_until(data.get('valid_until', ''))
    result['apple'] = apple_settings(data.get('apple'))
    result['visible_fields'], result['custom_fields'] = information_fields(data)
    return result


def default_program(name='Gol Dorado', logo=''):
    return {'business': name, 'name': 'Club ' + name, 'goal': 7,
            'description': ('Un sello por cada día que alquiles una cancha.' if name == 'Gol Dorado'
                            else 'Un sello por cada visita.'),
            'reward': '1 hora de cancha' if name == 'Gol Dorado' else 'Un premio especial',
            'conditions': 'Un sello por visita y por día.',
            'primary': '#183E37', 'secondary': '#D9E9B4',
            'logo': logo or '/assets/gol_dorado_logo.png',
            'empty': '', 'stamp': '', 'final': '', 'reward_image': '', 'stamps_enabled': True,
            'progress_style': 'stamps', 'valid_until': '', 'stamp_icon': '', 'final_special': False, 'final_icon': '', 'apple': {'logo_text': '', 'strip': True},
            'visible_fields': list(DEFAULT_VISIBLE), 'custom_fields': []}
