"""Mapper Wallet único: plantilla oficial, proyección REST y vista previa.

Solo representa el ledger existente; no escribe ni transforma sellos/canjes.
"""
from domain.program import card_modules, class_modules, contrast_color


def image(uri, description):
    return {'sourceUri': {'uri': uri}, 'contentDescription': {
        'defaultValue': {'language': 'es', 'value': description}}} if uri else None


def balances(card):
    return {'remaining': max(0, card['goal']-card['stamps']),
            'rewards': int(not card['redeemed'] and card['stamps'] >= card['goal'])}


def field(path):
    return {'firstValue': {'fields': [{'fieldPath': path}]}}


def template(layout='balance_first'):
    owner = {'twoItems': {'startItem': field('object.accountName'), 'endItem': field('object.accountId')}}
    balance = {'twoItems': {'startItem': field('object.loyaltyPoints.balance'),
                            'endItem': field('object.secondaryLoyaltyPoints.balance')}}
    return {'cardTemplateOverride': {'cardRowTemplateInfos':
        [owner, balance] if layout == 'holder_first' else [balance, owner]}}


def class_payload(program, class_id, logo):
    return {'id': class_id, 'issuerName': program['business'], 'programName': program['name'],
            'reviewStatus': 'UNDER_REVIEW', 'hexBackgroundColor': program['primary'],
            'programLogo': image(logo, 'Logotipo de '+program['business']),
            'accountNameLabel': 'Titular', 'accountIdLabel': 'Tarjeta',
            'classTemplateInfo': template(program.get('front_layout')),
            'textModulesData': class_modules(program),
            'heroImage': image(program.get('hero', ''), 'Imagen de '+program['name'])}


def object_payload(program, card, class_id, object_id, public_url=''):
    balance = balances(card)
    body = {'id': object_id, 'classId': class_id, 'state': 'ACTIVE',
            'accountName': card['name'], 'accountId': card['id'],
            'barcode': {'type': 'QR_CODE', 'value': card['id']},
            'loyaltyPoints': {'label': 'Restantes', 'balance': {'int': balance['remaining']}},
            'secondaryLoyaltyPoints': {'label': 'Premios', 'balance': {'int': balance['rewards']}},
            'textModulesData': card_modules(program, card), 'heroImage': None,
            'imageModulesData': ([{'id': 'reward_image', 'mainImage': image(program['wallet_reward_image'],
                                 'Recompensa')} ] if program.get('wallet_reward_image') else [])}
    if public_url:
        body['linksModuleData'] = {'uris': [{'uri': public_url, 'description': 'Ver o recuperar mi tarjeta'}]}
    return body


def preview(program, card=None):
    card = card or {'name': 'Alex García', 'id': 'VISTA-PREVIA', 'stamps': 0,
                    'goal': program['goal'], 'redeemed': 0}
    obj = object_payload(program, card, 'preview.class', 'preview.object')
    cls = class_payload(program, 'preview.class', program['logo'])
    return {'background': cls['hexBackgroundColor'], 'ink': contrast_color(cls['hexBackgroundColor']),
            'business': cls['issuerName'], 'name': cls['programName'],
            'logo': cls['programLogo']['sourceUri']['uri'], 'hero': program.get('hero', ''),
            'holder': obj['accountName'], 'code': obj['accountId'],
            'remaining': obj['loyaltyPoints']['balance']['int'],
            'rewards': obj['secondaryLoyaltyPoints']['balance']['int'],
            'remaining_label': obj['loyaltyPoints']['label'], 'rewards_label': obj['secondaryLoyaltyPoints']['label'],
            'layout': program.get('front_layout', 'balance_first'),
            'details': cls['textModulesData']+obj['textModulesData']}
