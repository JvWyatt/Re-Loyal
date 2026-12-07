"""Firma de emisión, independiente del token OAuth usado para REST."""
import time

import jwt


def save_link(account, object_id, origins):
    claims = {'iss': account['client_email'], 'aud': 'google', 'typ': 'savetowallet',
              'iat': int(time.time()), 'origins': origins,
              'payload': {'loyaltyObjects': [{'id': object_id}]}}
    token = jwt.encode(claims, account['private_key'], algorithm='RS256')
    if len(token) > 1800:
        raise ValueError('JWT de Wallet demasiado largo; revisa los orígenes configurados.')
    return 'https://pay.google.com/gp/v/save/' + token
