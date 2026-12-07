"""Validación y modelos efímeros; sin almacenamiento de clientes."""
import base64
import hashlib
import io
import json
import re
from uuid import NAMESPACE_URL, uuid4, uuid5

import qrcode


class ValidationError(ValueError):
    pass


def validate(data):
    result = {}
    for key, label, limit in [('business', 'Comercio', 80), ('customer', 'Cliente', 80),
                               ('description', 'Descripción', 300), ('reward', 'Recompensa', 200),
                               ('email', 'Correo', 254)]:
        value = data.get(key, '')
        if not isinstance(value, str):
            raise ValidationError(f'{label}: texto inválido.')
        value = value.strip()
        if (key != 'email' and not value) or len(value) > limit:
            raise ValidationError(f'{label}: obligatorio, máximo {limit} caracteres.' if key != 'email'
                                  else f'{label}: máximo {limit} caracteres.')
        result[key] = value
    if result['email'] and not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+', result['email']):
        raise ValidationError('Correo electrónico inválido.')
    for key in ('primary', 'secondary'):
        value = data.get(key, '')
        if not isinstance(value, str) or not re.fullmatch(r'#[0-9A-Fa-f]{6}', value):
            raise ValidationError('Los colores deben tener formato #RRGGBB.')
        result[key] = value.upper()
    stamps = str(data.get('stamps', ''))
    if not re.fullmatch(r'[0-9]{1,3}', stamps) or not 1 <= int(stamps) <= 100:
        raise ValidationError('La meta debe ser un entero entre 1 y 100 sellos.')
    result['stamps'] = int(stamps)
    return result


def identifiers(card, config, *, customer_id=None, object_suffix=None):
    # Las opciones solo proceden de un formulario firmado por el servidor, nunca de IDs sin verificar.
    # Identidad experimental derivada del nombre; no identifica comercios reales homónimos.
    merchant = uuid5(NAMESPACE_URL, 're-loyal:' + card['business'].casefold())
    program = {k: card[k] for k in ('business', 'description', 'reward', 'stamps', 'primary', 'secondary')}
    program['logo'] = config.logo
    digest = hashlib.sha256(json.dumps(program, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:32]
    issuer = config.issuer if config.mode == 'real' else 'demo'
    return {'merchant_id': str(merchant), 'customer_id': customer_id or str(uuid4()),
            'class_id': f'{issuer}.{config.suffix}-{merchant.hex}-{digest}',
            'object_id': f'{issuer}.{object_suffix or uuid4().hex}'}


def qr_data(identifier):
    image = qrcode.make(identifier)
    stream = io.BytesIO()
    image.save(stream, format='PNG')
    return 'data:image/png;base64,' + base64.b64encode(stream.getvalue()).decode('ascii')
