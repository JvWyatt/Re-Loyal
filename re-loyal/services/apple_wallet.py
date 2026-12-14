"""Apple Wallet (PassKit): diseño y estructura listos; la emisión sigue desactivada.

Todo lo que no depende de las credenciales de Apple está implementado: el mapeo del programa a
`pass.json` (tarjeta de tipo `storeCard`) y la vista previa del editor. Lo único que falta para
emitir es firmar y empaquetar el `.pkpass`, que requiere la membresía de desarrollador, el
certificado de pase y el certificado intermedio WWDR. Cuando existan, basta con configurar las
variables APPLE_* y completar `build_pkpass`: no hay que rediseñar nada más.

Limitaciones reales del formato (no son opciones del negocio): el logotipo ocupa la esquina
superior izquierda (máx. 160×50 pt), la franja (strip) de una `storeCard`
mide 375×144 pt (se entrega a 3x: 1125×432), los campos secundarios y auxiliares se reparten
en filas fijas y el QR se centra abajo con su texto alternativo. El reverso lista los detalles.
"""
from domain.program import SAMPLE_CODE, card_modules, class_modules, contrast_color, progress_field

REQUIRED = (('APPLE_PASS_TYPE_ID', 'Pass Type ID (identificador del tipo de pase)'),
            ('APPLE_TEAM_ID', 'Team ID de la cuenta de desarrollador'),
            ('APPLE_CERT_FILE', 'Certificado de pase (.pem)'),
            ('APPLE_KEY_FILE', 'Clave privada del certificado (.pem)'),
            ('APPLE_WWDR_FILE', 'Certificado intermedio WWDR de Apple (.pem)'))


class AppleWalletDisabled(Exception):
    """La emisión real no está habilitada todavía."""


def readiness(env):
    """Qué falta para activar la emisión. `env` es un mapa tipo os.environ."""
    missing = [label for key, label in REQUIRED if not str(env.get(key, '')).strip()]
    return {'ready': False if missing else True, 'missing': missing}


def colors(program):
    background = program['primary']
    foreground = contrast_color(background)
    return {'backgroundColor': background, 'foregroundColor': foreground, 'labelColor': foreground}


def view(program, card=None):
    """Lo que dibuja la vista previa: los mismos datos que irían en `pass.json`."""
    apple = program.get('apple') or {}
    sample = card or {'name': 'Nombre del cliente', 'id': SAMPLE_CODE, 'stamps': 0,
                      'goal': program['goal'], 'redeemed': 0}
    label, value = progress_field(program, sample)
    return {**colors(program), 'business': program['business'], 'program': program['name'],
            'logo_text': apple.get('logo_text') or program['business'], 'strip': apple.get('strip', True),
            # Fila secundaria: titular a la izquierda y progreso alineado a la derecha.
            'secondary': [{'label': 'TITULAR', 'value': sample['name']},
                          {'label': label.upper(), 'value': value}],
            'auxiliary': [{'label': 'RECOMPENSA', 'value': program['reward']}],
            'barcode_text': sample['id'],
            'back': [{'label': d['header'], 'value': d['body']}
                     for d in class_modules(program) + card_modules(program, sample)]}


def pass_json(program, card, *, pass_type_id='pass.example', team_id='TEAMID', serial=None, web_url=''):
    """`pass.json` de una tarjeta de fidelización. No firma ni empaqueta."""
    data = view(program, card)
    body = {'formatVersion': 1, 'passTypeIdentifier': pass_type_id, 'teamIdentifier': team_id,
            'serialNumber': serial or card['id'], 'organizationName': program['business'],
            'description': program['name'], 'logoText': data['logo_text'],
            'backgroundColor': _rgb(data['backgroundColor']), 'foregroundColor': _rgb(data['foregroundColor']),
            'labelColor': _rgb(data['labelColor']),
            'storeCard': {
                'secondaryFields': [
                    {'key': 'holder', 'label': data['secondary'][0]['label'], 'value': data['secondary'][0]['value']},
                    {'key': 'progress', 'label': data['secondary'][1]['label'], 'value': data['secondary'][1]['value'],
                     'textAlignment': 'PKTextAlignmentRight'}],
                'auxiliaryFields': [{'key': 'reward', 'label': data['auxiliary'][0]['label'], 'value': data['auxiliary'][0]['value']}],
                'backFields': [{'key': f'detail{index}', 'label': item['label'], 'value': item['value']}
                               for index, item in enumerate(data['back'])]},
            # `altText` es exactamente el contenido del QR.
            'barcodes': [{'format': 'PKBarcodeFormatQR', 'message': card['id'],
                          'messageEncoding': 'iso-8859-1', 'altText': data['barcode_text']}]}
    if web_url:
        body['webServiceURL'] = web_url
    return body


def _rgb(value):
    return 'rgb(%d, %d, %d)' % tuple(int(value[i:i + 2], 16) for i in (1, 3, 5))


def build_pkpass(*_args, **_kwargs):
    """Firma y empaqueta el .pkpass. Pendiente de las credenciales de Apple."""
    raise AppleWalletDisabled('La emisión para Apple Wallet todavía no está habilitada.')
