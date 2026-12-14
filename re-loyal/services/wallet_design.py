"""Mapper Wallet único: plantilla oficial, proyección REST y vista previa.

Solo representa el ledger existente; no escribe ni transforma sellos/canjes.
"""
from domain.program import SAMPLE_CODE, card_modules, class_modules, contrast_color, progress_field

# Súbelo cuando cambie la plantilla o el contenido enviado a Google: las tarjetas ya emitidas se
# vuelven a sincronizar solas (sin volver a emitirlas).
MAPPER_VERSION = 5


def image(uri, description):
    return {'sourceUri': {'uri': uri}, 'contentDescription': {
        'defaultValue': {'language': 'es', 'value': description}}} if uri else None


def balances(card):
    current = int(not card['redeemed'] and card['stamps'] >= card['goal'])
    return {'remaining': max(0, card['goal']-card['stamps']),
            'rewards': int(card.get('pending_rewards', current))}


def field(path):
    return {'firstValue': {'fields': [{'fieldPath': path}]}}


def template():
    """Una sola fila fija: titular a la izquierda y progreso a la derecha (`twoItems`).

    El identificador no es un campo visible: va en el QR y como texto bajo el QR."""
    return {'cardTemplateOverride': {'cardRowTemplateInfos': [
        {'twoItems': {'startItem': field('object.accountName'),
                      'endItem': field('object.loyaltyPoints.balance')}}]}}


def class_payload(program, class_id, logo):
    # El título grande de la tarjeta es el premio; el nombre del negocio va encima (`issuerName`).
    return {'id': class_id, 'issuerName': program['business'], 'programName': program['reward'],
            'reviewStatus': 'UNDER_REVIEW', 'hexBackgroundColor': program['primary'],
            'programLogo': image(logo, 'Logotipo de '+program['business']),
            'accountNameLabel': 'Titular',
            'classTemplateInfo': template(),
            'textModulesData': class_modules(program),
            'heroImage': image(program.get('hero', ''), 'Imagen de '+program['name'])}


def object_payload(program, card, class_id, object_id, public_url=''):
    label, value = progress_field(program, card)
    body = {'id': object_id, 'classId': class_id, 'state': 'ACTIVE',
            'accountName': card['name'], 'accountId': card['id'],
            # Texto bajo el QR: exactamente lo codificado, para poder escribirlo a mano.
            'barcode': {'type': 'QR_CODE', 'value': card['id'], 'alternateText': card['id']},
            # Texto, no entero: un 0 numérico se omite al serializar y se ve vacío. `int: None`
            # borra el saldo numérico de objetos emitidos antes (solo un subtipo puede estar activo).
            'loyaltyPoints': {'label': label, 'balance': {'string': value, 'int': None}},
            'secondaryLoyaltyPoints': None,
            'textModulesData': card_modules(program, card), 'heroImage': None,
            'imageModulesData': ([{'id': 'reward_image', 'mainImage': image(program['wallet_reward_image'],
                                 'Recompensa')} ] if program.get('wallet_reward_image') else [])}
    if program.get('valid_until'):
        body['validTimeInterval'] = {'end': {'date': program['valid_until'] + 'T23:59:59'}}
    # Los detalles quedan para los mensajes: sin enlaces ni módulos repetidos. `None` retira los de versiones anteriores.
    body['linksModuleData'] = None
    return body


def preview(program, card=None):
    card = card or {'name': 'Nombre del cliente', 'id': SAMPLE_CODE, 'stamps': 0,
                    'goal': program['goal'], 'redeemed': 0}
    obj = object_payload(program, card, 'preview.class', 'preview.object')
    cls = class_payload(program, 'preview.class', program['logo'])
    return {'background': cls['hexBackgroundColor'], 'ink': contrast_color(cls['hexBackgroundColor']),
            'business': cls['issuerName'], 'name': cls['programName'],
            'logo': cls['programLogo']['sourceUri']['uri'], 'hero': program.get('hero', ''),
            'holder': obj['accountName'], 'code': obj['accountId'],
            'progress': obj['loyaltyPoints']['balance']['string'],
            'remaining': balances(card)['remaining'],
            'rewards': balances(card)['rewards'],
            'progress_label': obj['loyaltyPoints']['label'], 'rewards_label': 'Premios',
            'details': cls['textModulesData']+obj['textModulesData']}
