"""Regresiones de la revisión final: términos por ciclo y entregas durables.

Todo usa bases ficticias y transporte simulado; no hay llamadas reales a Google/push.
"""
import json
import re
from datetime import datetime, timedelta, timezone
from unittest.mock import Mock

import pytest

from app import create_app
from domain.program import PlatformError
from services.wallet_design import balances
from services.wallet_worker import WalletWorker
from tests.helpers import add_stamps
from tests.test_platform import actor, enroll, login, platform, post
from tests.test_wallet_platform import setup, transport


def test_finish_projects_original_terms_in_wallet_object(setup, transport):
    store, sync, bid, cid, aid = setup
    add_stamps(store, bid, cid, aid, 2)
    old = store.card_program(bid, cid)
    changed = store.program(bid)
    changed.update(goal=9, progress_style='bar', reward='Premio nuevo', conditions='Condiciones nuevas',
                   visible_fields=['reward', 'status', 'remaining', 'conditions'])
    store.save_program(bid, changed)
    store.publish(bid)  # finish: el ciclo no vacío conserva sus condiciones.

    card = store.card(bid, cid)
    assert (card['goal'], card['stamps']) == (old['goal'], 2)
    current = store.card_program(bid, cid)
    assert current['reward'] == old['reward'] and current['conditions'] == old['conditions']
    store.config.public_base = 'https://loyalty.example.test'
    assert sync.sync(bid, cid)
    card = store.card(bid, cid)
    oid = card['object_id']
    body = transport.resources['loyaltyObject/' + oid]
    modules = {item['id']: item['body'] for item in body['textModulesData']}
    assert modules['reward'] == old['reward'] and modules['conditions'] == old['conditions']
    assert 'Premio nuevo' not in json.dumps(body) and 'Condiciones nuevas' not in json.dumps(body)
    assert body['heroImage']['sourceUri']['uri'].split('/')[-2] == card['terms_id']
    class_body = transport.resources['loyaltyClass/' + body['classId']]
    assert all(item['id'] != 'conditions' for item in class_body['textModulesData'])






















