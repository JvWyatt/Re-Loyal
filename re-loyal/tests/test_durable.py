"""Migraciones y outbox sobre datos ficticios. Ninguna llamada Google real."""
from concurrent.futures import ThreadPoolExecutor
import json
import sqlite3
from unittest.mock import Mock

import pytest

from repositories.jobs import Jobs, enqueue
from repositories.migrations import _upgrade, migrate, CURRENT_VERSION
from repositories.platform import PlatformRepository
from services.wallet_worker import WalletWorker
from tests.test_platform import platform, actor, enroll
from tests.test_wallet_platform import setup, transport
from tests.test_wallet_messages import draft


def legacy(path, version):
    with sqlite3.connect(path) as db:
        for target in range(1, version+1):
            _upgrade(db, target)
        db.execute(f'PRAGMA user_version={version}')
        db.execute("INSERT INTO businesses(id,name,slug,created_at) VALUES('b','Ficticio','ficticio','old')")
        db.execute("INSERT INTO users VALUES('u','u@example.test','original-hash','business','b')")
        db.execute("INSERT INTO programs(business_id,draft,class_id) VALUES('b','{}','123.original')")
        db.execute('''INSERT INTO cards(id,business_id,name,phone,recovery_hash,consent_at,goal,
            created_at,stamps,object_id,has_users) VALUES('c','b','Ficticio','123456789','hash','old',7,'old',3,'123.card-original',1)''')
        if version == 1:
            db.execute("INSERT INTO movements VALUES('m','b','c','stamp','2026-01-01','u','old')")
        else:
            db.execute("INSERT INTO movements VALUES('m','b','c','stamp','2026-01-01','u','old',3,1,0,'op')")


@pytest.mark.parametrize('version', [1, 2, 3, 4])
def test_upgrade_preserves_identity_history_and_backup(tmp_path, version):
    path = tmp_path/'legacy.sqlite3'
    legacy(path, version)
    backups = migrate(path)
    assert len(backups) == CURRENT_VERSION-version
    with sqlite3.connect(path) as db:
        assert db.execute('PRAGMA user_version').fetchone()[0] == CURRENT_VERSION
        assert db.execute('PRAGMA foreign_key_check').fetchall() == []
        assert db.execute('PRAGMA journal_mode').fetchone()[0] == 'wal'
        assert db.execute('SELECT id,stamps,object_id,has_users,recovery_hash FROM cards').fetchone() == ('c',3,'123.card-original',1,'hash')
        assert db.execute('SELECT password_hash FROM users').fetchone()[0] == 'original-hash'
        assert db.execute('SELECT class_id FROM programs').fetchone()[0] == '123.original'
        assert db.execute('SELECT id,card_id FROM movements').fetchone() == ('m','c')
        assert db.execute('SELECT COUNT(*) FROM wallet_jobs').fetchone()[0] == 0
    with sqlite3.connect(backups[0]) as db:
        assert db.execute('PRAGMA user_version').fetchone()[0] == version
        assert db.execute('SELECT stamps FROM cards').fetchone()[0] == 3
    assert all(p.stat().st_mode & 0o077 == 0 for p in backups)
    assert migrate(path) == []


def test_failed_migration_rolls_back_ddl_data_and_version(tmp_path):
    path = tmp_path/'rollback.sqlite3'
    legacy(path, 3)
    def fail(db, target):
        db.execute("UPDATE cards SET stamps=0")
        raise RuntimeError('interrupción simulada')
    with pytest.raises(RuntimeError):
        migrate(path, failpoint=fail)
    with sqlite3.connect(path) as db:
        assert db.execute('PRAGMA user_version').fetchone()[0] == 3
        assert db.execute('SELECT stamps FROM cards').fetchone()[0] == 3
        assert not db.execute("SELECT 1 FROM sqlite_master WHERE name='wallet_jobs'").fetchone()
    original_backup = path.with_name('rollback.pre-v4.sqlite3').read_bytes()
    migrate(path)
    assert path.with_name('rollback.pre-v4.sqlite3').read_bytes() == original_backup
    assert len(list(tmp_path.glob('rollback.pre-v4.*sqlite3'))) == 2


def test_factory_does_not_migrate_operational_database(tmp_path):
    from app import create_app
    from config import Config
    path = tmp_path/'unmigrated.sqlite3'
    legacy(path, 3)
    before = path.read_bytes()
    config = Config({'APP_ENV':'development', 'SECRET_KEY':'explicit-test', 'PLATFORM_DATABASE':str(path)})
    with pytest.raises(ValueError, match='migración'):
        create_app(config)
    assert path.read_bytes() == before
    assert not list(tmp_path.glob('*.pre-v*'))


def test_concurrent_migrators_and_unusual_path(tmp_path):
    path = tmp_path/'base # prueba.sqlite3'
    legacy(path, 3)
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _:migrate(path), range(2)))
    assert sum(len(result) for result in results) == CURRENT_VERSION-3
    repo = PlatformRepository(path, initialize=False)
    with repo.read() as db:
        assert db.execute('SELECT stamps FROM cards').fetchone()[0] == 3


def test_unknown_or_future_database_is_not_modified(tmp_path):
    for future in (False, True):
        path = tmp_path/f'incompatible-{future}.sqlite3'
        if future:
            legacy(path, 3)
            with sqlite3.connect(path) as db:
                db.execute('PRAGMA user_version=99')
        else:
            with sqlite3.connect(path) as db:
                db.execute('CREATE TABLE foreign_app(id)')
        before = path.read_bytes()
        with pytest.raises(ValueError):
            migrate(path)
        assert path.read_bytes() == before


def test_read_does_not_block_writer_and_cannot_write(platform):
    _, store, bid = platform
    with store.repo.read() as reader:
        before = reader.execute('SELECT name FROM businesses WHERE id=?', (bid,)).fetchone()[0]
        with store.repo.transaction() as writer:
            writer.execute('UPDATE businesses SET name=? WHERE id=?', ('Nuevo', bid))
        assert reader.execute('SELECT name FROM businesses WHERE id=?', (bid,)).fetchone()[0] == before
        with pytest.raises(sqlite3.OperationalError):
            reader.execute('UPDATE businesses SET name=?', ('No permitido',))
    assert store.business(bid)['name'] == 'Nuevo'


def test_enqueue_is_atomic_and_deduplicated(platform):
    _, store, bid = platform
    with pytest.raises(RuntimeError):
        with store.repo.transaction() as db:
            enqueue(db, 'program', bid, key='rollback')
            raise RuntimeError()
    with store.repo.transaction() as db:
        assert db.execute('SELECT COUNT(*) FROM wallet_jobs').fetchone()[0] == 0
        enqueue(db, 'program', bid, key='once')
        enqueue(db, 'program', bid, key='once')
    with store.repo.read() as db:
        assert db.execute('SELECT COUNT(*) FROM wallet_jobs').fetchone()[0] == 1


def test_concurrent_claim_crash_recovery_and_stale_owner_fencing(platform):
    _, store, bid = platform
    with store.repo.transaction() as db:
        enqueue(db, 'program', bid, key='claim')
    jobs = Jobs(store.repo)
    with ThreadPoolExecutor(max_workers=2) as pool:
        claims = list(pool.map(lambda owner: jobs.claim(owner, tick=10), ['first','second']))
    old = next(row for row in claims if row)
    assert sum(row is not None for row in claims) == 1
    assert jobs.claim('third', tick=909) is None
    new = jobs.claim('third', tick=911)
    assert new['attempts'] == 2
    jobs.finish(old)
    with store.repo.read() as db:
        assert db.execute('SELECT status FROM wallet_jobs').fetchone()[0] == 'running'
    jobs.finish(new)
    with store.repo.read() as db:
        assert db.execute('SELECT status FROM wallet_jobs').fetchone()[0] == 'done'


def test_new_operations_enqueue_but_worker_does_not_adopt_historical(setup, transport):
    store, sync, bid, cid, aid = setup
    with store.repo.read() as db:
        before = db.execute('SELECT COUNT(*) FROM wallet_jobs').fetchone()[0]
    assert before == 2  # Publicación y alta, con IDs solamente.
    with store.repo.transaction() as db:
        db.execute('DELETE FROM wallet_jobs')
    worker = WalletWorker(store, sync=sync)
    assert not worker.run_once()
    assert transport.calls == []
    assert worker.adopt_pending() == 1
    assert worker.adopt_pending() == 0
    assert transport.calls == []
    assert worker.run_once()
    assert store.card(bid,cid)['wallet_state'] == 'ready'
    store.movement(bid,cid,'stamp',aid,operation_key='once')
    store.movement(bid,cid,'stamp',aid,operation_key='once')
    with store.repo.read() as db:
        assert db.execute("SELECT COUNT(*) FROM wallet_jobs WHERE dedupe_key=?", (f'card:{cid}:2',)).fetchone()[0] == 1


def test_worker_backoff_is_bounded_and_preserves_business_commit(setup):
    store, _, bid, cid, aid = setup
    store.movement(bid,cid,'stamp',aid)
    with store.repo.read() as db:
        job_id = db.execute("SELECT id FROM wallet_jobs WHERE dedupe_key=?", (f'card:{cid}:2',)).fetchone()[0]
    worker = WalletWorker(store, sync=Mock(sync=Mock(return_value=False)))
    assert worker.run_once(job_id=job_id)
    with store.repo.read() as db:
        row = db.execute('SELECT * FROM wallet_jobs WHERE id=?', (job_id,)).fetchone()
        assert row['status'] == 'queued' and row['attempts'] == 1 and row['available_at'] > 0
    assert not worker.run_once(job_id=job_id)
    for attempt in range(2,9):
        with store.repo.transaction() as db:
            db.execute('UPDATE wallet_jobs SET available_at=0 WHERE id=?', (job_id,))
        worker.run_once(job_id=job_id)
    with store.repo.read() as db:
        assert db.execute('SELECT status FROM wallet_jobs WHERE id=?', (job_id,)).fetchone()[0] == 'failed'
    assert store.card(bid,cid)['stamps'] == 1


def test_crash_after_message_accept_is_reconciled_without_second_post(setup, transport, monkeypatch):
    campaigns, campaign, oid = draft(setup, transport)
    store, sync, bid, cid, aid = setup
    campaigns.confirm(bid,aid,campaign,background=True)
    with store.repo.read() as db:
        job = db.execute("SELECT id FROM wallet_jobs WHERE kind='message'").fetchone()[0]
    original = campaigns.wallet.message
    def crash(*args, **kwargs):
        original(*args, **kwargs)
        raise SystemExit('crash después de aceptación')
    monkeypatch.setattr(campaigns.wallet, 'message', crash)
    with pytest.raises(SystemExit):
        WalletWorker(store, campaigns=campaigns).run_once(job_id=job)
    with store.repo.transaction() as db:
        db.execute('UPDATE wallet_jobs SET lease_until=0 WHERE id=?', (job,))
        db.execute('UPDATE wallet_recipients SET lease_until=0 WHERE campaign_id=?', (campaign,))
    monkeypatch.setattr(campaigns.wallet, 'message', original)
    assert WalletWorker(store, campaigns=campaigns).run_once(job_id=job)
    assert campaigns.campaign(bid,campaign)[1][0]['status'] == 'accepted'
    assert sum(r.endswith('/addMessage') for _,r,_ in transport.calls) == 1


def test_unknown_absent_message_stops_at_uncertain_without_post(setup, transport, monkeypatch):
    from services.google_wallet import WalletError
    campaigns, campaign, _ = draft(setup,transport)
    store, _, bid, cid, aid = setup
    original = campaigns.wallet.message
    monkeypatch.setattr(campaigns.wallet,'message',Mock(side_effect=WalletError('Respuesta perdida')))
    campaigns.confirm(bid,aid,campaign)
    with store.repo.transaction() as db:
        db.execute("UPDATE wallet_jobs SET available_at=0 WHERE kind='message'")
        job = db.execute("SELECT id FROM wallet_jobs WHERE kind='message'").fetchone()[0]
    monkeypatch.setattr(campaigns.wallet,'message',original)
    worker = WalletWorker(store,campaigns=campaigns)
    assert worker.run_once(job_id=job)
    assert not worker.run_once(job_id=job)
    with store.repo.read() as db:
        assert db.execute('SELECT status FROM wallet_jobs WHERE id=?', (job,)).fetchone()[0] == 'uncertain'
    assert campaigns.campaign(bid,campaign)[1][0]['status'] == 'unknown'
    assert not any(r.endswith('/addMessage') for _,r,_ in transport.calls)


def test_profile_cycle_and_publish_enqueue_and_rollback_with_business_change(setup, transport, monkeypatch):
    store, sync, bid, cid, aid = setup
    card = store.card(bid,cid)
    store.update_customer(bid,cid,{'name':'Actualizado','phone':card['phone']})
    store.config.test_tools = True
    store.movement(bid,cid,'stamp',aid,quantity=7,test=True)
    store.movement(bid,cid,'redeem',aid)
    store.next_cycle(bid,cid,aid,1)
    program = store.program(bid)
    program['primary'] = '#123456'
    store.save_program(bid,program)
    store.publish(bid)
    with store.repo.read() as db:
        assert db.execute("SELECT COUNT(*) FROM wallet_jobs WHERE kind='program'").fetchone()[0] == 2
        assert {r[0] for r in db.execute("SELECT dedupe_key FROM wallet_jobs WHERE kind='card'")} == {f'card:{cid}:{v}' for v in range(1,7)}
    before = store.card(bid,cid)
    monkeypatch.setattr('services.platform_service.enqueue_job', Mock(side_effect=RuntimeError('outbox no disponible')))
    with pytest.raises(RuntimeError):
        store.update_customer(bid,cid,{'name':'No confirmado','phone':card['phone']})
    assert store.card(bid,cid) == before


def test_deleted_card_cancels_jobs_and_revoke_is_targeted(setup, transport):
    store, sync, bid, cid, aid = setup
    assert sync.sync(bid,cid)
    second, _ = enroll(store,bid, '123456788')
    assert sync.sync(bid,second)
    store.delete_customer(bid,cid,aid)
    store.delete_customer(bid,second,aid)
    with store.repo.read() as db:
        assert db.execute("SELECT COUNT(*) FROM wallet_jobs WHERE kind='card' AND status!='cancelled'").fetchone()[0] == 0
        job = db.execute("SELECT id FROM wallet_jobs WHERE kind='revoke' AND card_id=?", (cid,)).fetchone()[0]
    assert WalletWorker(store,sync=sync).run_once(job_id=job)
    states = {r['card_id']:r['status'] for r in store.revocations(bid)}
    assert states[cid] == 'done' and states[second] == 'pending'
