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
from services.push import PushCampaigns
from services.wallet_campaigns import WalletCampaigns
from services.wallet_design import balances
from services.wallet_worker import WalletWorker
from tests.test_loyalty_evolution import valid_subscription
from tests.test_platform import actor, enroll, login, platform, post
from tests.test_wallet_messages import draft
from tests.test_wallet_platform import setup, transport


def test_finish_projects_original_terms_in_wallet_object(setup, transport):
    store, sync, bid, cid, aid = setup
    store.config.test_tools = True
    store.movement(bid, cid, 'stamp', aid, quantity=2, test=True)
    old = store.card_program(bid, cid)
    changed = store.program(bid)
    changed.update(goal=9, reward='Premio nuevo', conditions='Condiciones nuevas',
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


def test_customer_card_and_png_use_cycle_terms(platform, monkeypatch):
    app, store, bid = platform
    store.publish(bid)
    cid, _ = enroll(store, bid)
    store.config.test_tools = True
    aid = actor(store, bid)
    store.movement(bid, cid, 'stamp', aid, quantity=2, test=True)
    old_reward = store.card_program(bid, cid)['reward']
    changed = store.program(bid)
    changed.update(goal=9, reward='Premio nuevo', conditions='Condiciones nuevas')
    store.save_program(bid, changed)
    store.publish(bid)
    client = app.test_client()
    with client.session_transaction() as session:
        session['card:' + bid] = cid
    html = client.get('/p/gol-dorado/card').get_data(as_text=True)
    assert old_reward in html and 'Premio nuevo' not in html and 'Condiciones nuevas' not in html
    captured = {}
    monkeypatch.setattr('web.customer.render_card', lambda program, *args: captured.setdefault('program', program) and b'PNG')
    response = client.get('/p/gol-dorado/card.png')
    assert response.status_code == 200
    assert captured['program']['reward'] == old_reward
    assert captured['program']['conditions'] != 'Condiciones nuevas'


def test_previous_cycle_reward_is_visible_redeemable_and_idempotent(platform):
    app, store, bid = platform
    store.publish(bid)
    cid, _ = enroll(store, bid)
    store.config.test_tools = True
    aid = actor(store, bid)
    store.movement(bid, cid, 'stamp', aid, quantity=7, test=True)
    old_reward = store.earned_rewards(bid, cid)[0]['reward_label']
    changed = store.program(bid)
    changed.update(goal=5, reward='Premio nuevo')
    store.save_program(bid, changed)
    rows, fingerprint = store.loyalty().impacts(bid, 'reset')
    store.loyalty().transition(bid, aid, 'reset', 'Revisión de premio anterior', fingerprint, 'reset-with-pending')
    card = store.card(bid, cid)
    assert (card['cycle'], card['stamps'], card['redeemed'], card['pending_rewards']) == (2, 0, 0, 1)
    assert balances(card)['rewards'] == 1

    client = app.test_client()
    login(client)
    html = client.get('/business/scan?code=' + cid).get_data(as_text=True)
    assert old_reward in html and 'name="reward_cycle" value="1"' in html and 'Premio nuevo' in html
    data = {'reward_cycle': '1', 'operation_key': 'redeem-old-http'}
    assert post(client, f'/business/customers/{cid}/redeem', data).status_code == 303
    assert post(client, f'/business/customers/{cid}/redeem', data).status_code == 303
    card = store.card(bid, cid)
    assert (card['cycle'], card['stamps'], card['redeemed'], card['pending_rewards']) == (2, 0, 0, 0)
    rewards = store.earned_rewards(bid, cid)
    assert [(row['cycle'], row['status']) for row in rewards] == [(1, 'redeemed')]
    redeems = [row for row in store.history(bid, cid) if row['kind'] == 'redeem']
    assert len(redeems) == 1 and redeems[0]['cycle'] == 1
    with pytest.raises(PlatformError):
        store.movement(bid, cid, 'redeem', aid, reward_cycle=1, operation_key='another-attempt')


def test_scheduled_reset_is_rejected_and_legacy_one_is_cancelled(platform):
    _, store, bid = platform
    store.publish(bid)
    cid, _ = enroll(store, bid)
    with store.repo.transaction() as db:
        db.execute('UPDATE cards SET stamps=4 WHERE id=?', (cid,))
    now = datetime.now(timezone.utc)
    base = store.program(bid, True)
    data = {'name': 'Corte', 'goal': 3, 'reward': 'Temporal', 'conditions': base['conditions'],
            'timezone': 'UTC', 'start_at': (now-timedelta(minutes=1)).isoformat(),
            'end_at': (now+timedelta(hours=1)).isoformat(), 'recurrence': 'none', 'policy': 'reset'}
    with pytest.raises(PlatformError):
        store.loyalty().schedule(bid, actor(store, bid), data)
    data['policy'] = 'finish'
    pid = store.loyalty().schedule(bid, actor(store, bid), data)
    with store.repo.transaction() as db:
        db.execute("UPDATE loyalty_promotions SET policy='reset' WHERE id=?", (pid,))
    store.loyalty().tick(now)
    card = store.card(bid, cid)
    assert (card['cycle'], card['stamps'], card['goal']) == (1, 4, base['goal'])
    assert store.program(bid, True)['reward'] == base['reward']
    with store.repo.read() as db:
        assert db.execute('SELECT state FROM loyalty_promotions WHERE id=?', (pid,)).fetchone()[0] == 'cancelled'
        assert db.execute('SELECT COUNT(*) FROM loyalty_transitions').fetchone()[0] == 0


def test_monthly_promotion_refreshes_base_between_occurrences(platform):
    _, store, bid = platform
    store.publish(bid)
    aid = actor(store, bid)
    base = store.program(bid, True)
    start = datetime(2026, 1, 10, 12, tzinfo=timezone.utc)
    pid = store.loyalty().schedule(bid, aid, {
        'name': 'Mensual', 'goal': 3, 'reward': 'Premio mensual', 'conditions': base['conditions'],
        'timezone': 'UTC', 'start_at': start.isoformat(), 'end_at': (start+timedelta(hours=2)).isoformat(),
        'recurrence': 'monthly', 'policy': 'finish'})
    loyalty = store.loyalty()
    loyalty.tick(start+timedelta(minutes=1))
    loyalty.tick(start+timedelta(days=1))
    changed = store.program(bid)
    changed.update(goal=9, reward='Base renovada')
    store.save_program(bid, changed)
    store.publish(bid)
    loyalty.tick(datetime(2026, 2, 10, 12, 1, tzinfo=timezone.utc))
    with store.repo.read() as db:
        snapshot = json.loads(db.execute('SELECT base_body FROM loyalty_promotions WHERE id=?', (pid,)).fetchone()[0])
        assert snapshot['reward'] == 'Base renovada' and snapshot['goal'] == 9
        assert db.execute('SELECT period FROM loyalty_promotions WHERE id=?', (pid,)).fetchone()[0] == 1
    loyalty.tick(datetime(2026, 2, 11, 12, 1, tzinfo=timezone.utc))
    restored = store.program(bid, True)
    assert restored['reward'] == 'Base renovada' and restored['goal'] == 9


def test_impact_preview_uses_one_consistent_snapshot(platform, monkeypatch):
    _, store, bid = platform
    store.publish(bid)
    enroll(store, bid)
    monkeypatch.setattr(store, 'program', Mock(side_effect=AssertionError('snapshot externo')))
    monkeypatch.setattr(store, 'cards', Mock(side_effect=AssertionError('snapshot externo')))
    rows, fingerprint = store.loyalty().impacts(bid, 'carry')
    assert len(rows) == 1
    with store.repo.read() as db:
        assert fingerprint == store.loyalty().fingerprint(db, bid)


def test_bulk_reset_replay_does_not_clear_new_progress(platform):
    app, store, bid = platform
    store.publish(bid)
    cid, _ = enroll(store, bid)
    store.config.test_tools = True
    aid = actor(store, bid)
    store.movement(bid, cid, 'stamp', aid, quantity=2, test=True)
    client = app.test_client()
    login(client)
    html = client.get('/business/customers').get_data(as_text=True)
    operation = re.search(r'name="operation_key" value="([^"]+)"', html)[1]
    data = {'cards': cid, 'confirm': 'yes', 'reason': 'Reinicio revisado', 'operation_key': operation}
    assert post(client, '/business/customers/reset', data).status_code == 303
    assert (store.card(bid, cid)['cycle'], store.card(bid, cid)['stamps']) == (2, 0)
    store.movement(bid, cid, 'stamp', aid, test=True, operation_key='after-reset')
    assert post(client, '/business/customers/reset', data).status_code == 303
    card = store.card(bid, cid)
    assert (card['cycle'], card['stamps']) == (2, 1)
    with store.repo.read() as db:
        assert db.execute('SELECT COUNT(*) FROM loyalty_transitions').fetchone()[0] == 1


def test_wallet_message_is_never_sent_after_expiry(setup, transport):
    campaigns, campaign, oid = draft(setup, transport)
    store, _, bid, cid, aid = setup
    campaigns.confirm(bid, aid, campaign, background=True)
    with store.repo.transaction() as db:
        job = db.execute("SELECT id FROM wallet_jobs WHERE kind='message'").fetchone()
        db.execute('UPDATE wallet_campaigns SET expires_at=? WHERE id=?',
                   ((datetime.now(timezone.utc)-timedelta(minutes=1)).isoformat(), campaign))
    assert WalletWorker(store, campaigns=campaigns).run_once(job_id=job[0])
    assert campaigns.campaign(bid, campaign)[1][0]['status'] == 'expired'
    with store.repo.read() as db:
        assert db.execute('SELECT status FROM wallet_jobs WHERE id=?', (job[0],)).fetchone()[0] == 'done'
    assert not any(resource.endswith('/addMessage') for _, resource, _ in transport.calls)


def test_push_temporary_failure_retries_after_backoff_exhaustion(platform, monkeypatch):
    _, store, bid = platform
    store.publish(bid)
    cid, _ = enroll(store, bid)
    aid = actor(store, bid)
    campaigns = PushCampaigns(store)
    campaigns.subscribe(bid, cid, valid_subscription())
    campaign = campaigns.prepare(bid, aid, 'Aviso', 'Contenido',
                                 (datetime.now(timezone.utc)+timedelta(days=1)).isoformat())
    assert campaigns.confirm(bid, aid, campaign) == 1
    calls = []
    def flaky(*args):
        calls.append(1)
        if len(calls) == 1:
            raise PlatformError('Fallo temporal')
        return 'sent'
    monkeypatch.setattr('services.push.send', flaky)
    with store.repo.read() as db:
        first = db.execute("SELECT id FROM wallet_jobs WHERE kind='push'").fetchone()[0]
    worker = WalletWorker(store)
    assert worker.run_once(job_id=first)
    content, deliveries = campaigns.campaign(bid, campaign)
    assert deliveries[0]['status'] == 'queued' and deliveries[0]['recipient_status'] == 'queued'
    with store.repo.transaction() as db:
        assert db.execute('SELECT status FROM wallet_jobs WHERE id=?', (first,)).fetchone()[0] == 'queued'
        # Simula el agotamiento de los ocho intentos sin esperar el backoff real.
        db.execute("UPDATE wallet_jobs SET status='failed',available_at=0,lease_until=0 WHERE id=?", (first,))
    assert campaigns.confirm(bid, aid, campaign) == 1
    with store.repo.read() as db:
        retry = db.execute("SELECT id,dedupe_key FROM wallet_jobs WHERE kind='push' AND status='queued'").fetchone()
        assert retry is not None and retry['id'] != first
    assert worker.run_once(job_id=retry['id'])
    content, deliveries = campaigns.campaign(bid, campaign)
    assert deliveries[0]['status'] == 'sent' and deliveries[0]['recipient_status'] == 'sent'
    assert len(calls) == 2 and campaigns.confirm(bid, aid, campaign) == 0


def test_push_expiry_refreshes_recipient_without_calling_provider(platform, monkeypatch):
    _, store, bid = platform
    store.publish(bid)
    cid, _ = enroll(store, bid)
    aid = actor(store, bid)
    campaigns = PushCampaigns(store)
    campaigns.subscribe(bid, cid, valid_subscription())
    campaign = campaigns.prepare(bid, aid, 'Aviso', 'Contenido',
                                 (datetime.now(timezone.utc)+timedelta(days=1)).isoformat())
    campaigns.confirm(bid, aid, campaign)
    delivery = campaigns.campaign(bid, campaign)[1][0]
    with store.repo.transaction() as db:
        db.execute('UPDATE push_campaigns SET expires_at=? WHERE id=?',
                   ((datetime.now(timezone.utc)-timedelta(minutes=1)).isoformat(), campaign))
    provider = Mock()
    monkeypatch.setattr('services.push.send', provider)
    assert campaigns.deliver(bid, delivery['id']) == 'expired'
    updated = campaigns.campaign(bid, campaign)[1][0]
    assert updated['status'] == 'expired' and updated['recipient_status'] == 'expired'
    assert campaigns.expire(bid) == 0
    provider.assert_not_called()


def test_monthly_promotion_closes_missed_occurrence(platform):
    _, store, bid = platform
    store.publish(bid)
    base = store.program(bid, True)
    loyalty = store.loyalty()
    start = datetime(2026, 1, 10, 12, tzinfo=timezone.utc)
    loyalty.schedule(bid, actor(store, bid), {
        'name': 'Mensual omitida', 'goal': 3, 'reward': 'Temporal',
        'conditions': base['conditions'], 'timezone': 'UTC',
        'start_at': start.isoformat(), 'end_at': (start+timedelta(hours=2)).isoformat(),
        'recurrence': 'monthly', 'policy': 'finish'})
    loyalty.tick(start+timedelta(minutes=1))
    # Sin tick al terminar enero: despierta durante la ocurrencia de febrero.
    loyalty.tick(datetime(2026, 2, 10, 12, 1, tzinfo=timezone.utc))
    loyalty.tick(datetime(2026, 2, 11, 12, tzinfo=timezone.utc))
    assert store.program(bid, True)['reward'] == base['reward']
    assert store.program(bid, True)['goal'] == base['goal']


@pytest.mark.parametrize('outcome', ['unknown', 'gone', 'sending'])
def test_push_uncertain_and_gone_are_terminal_without_history_loss(platform, monkeypatch, outcome):
    from services.push import PushUncertain
    _, store, bid = platform
    store.publish(bid)
    cid, _ = enroll(store, bid)
    campaigns = PushCampaigns(store)
    campaigns.subscribe(bid, cid, valid_subscription())
    campaign = campaigns.prepare(bid, actor(store, bid), 'Aviso', 'Contenido',
                                 (datetime.now(timezone.utc)+timedelta(days=1)).isoformat())
    campaigns.confirm(bid, actor(store, bid), campaign)
    delivery = campaigns.campaign(bid, campaign)[1][0]
    provider = Mock(side_effect=PushUncertain('Respuesta perdida')) if outcome == 'unknown' else Mock(return_value='gone')
    monkeypatch.setattr('services.push.send', provider)
    if outcome == 'sending':
        with store.repo.transaction() as db:
            db.execute("UPDATE push_deliveries SET status='sending' WHERE id=?", (delivery['id'],))
    expected = 'gone' if outcome == 'gone' else 'unknown'
    assert campaigns.deliver(bid, delivery['id']) == expected
    assert campaigns.deliver(bid, delivery['id']) == expected
    assert provider.call_count == (0 if outcome == 'sending' else 1)
    assert len(campaigns.campaign(bid, campaign)[1]) == 1
    if outcome == 'gone':
        assert not campaigns.has_subscription(bid, cid)
        assert campaigns.recipients(bid) == []
    with store.repo.read() as db:
        assert db.execute('PRAGMA foreign_key_check').fetchall() == []
