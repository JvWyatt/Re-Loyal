"""Outbox transaccional. Payloads con identificadores, sin datos de cliente."""
import json
import time
from datetime import datetime, timezone
from uuid import uuid4


def enqueue(db, kind, bid, *, cid=None, key, payload=None, available_at=0):
    stamp = datetime.now(timezone.utc).isoformat()
    db.execute('''INSERT INTO wallet_jobs(id,kind,business_id,card_id,payload,dedupe_key,created_at,updated_at,available_at)
        VALUES(?,?,?,?,?,?,?,?,?) ON CONFLICT(dedupe_key) DO NOTHING''',
        (uuid4().hex, kind, bid, cid, json.dumps(payload or {}), key, stamp, stamp,available_at))


class Jobs:
    def __init__(self, repo):
        self.repo = repo

    def claim(self, owner, *, job_id=None, tick=None):
        tick = int(time.time()) if tick is None else tick
        with self.repo.transaction() as db:
            row = db.execute('''SELECT * FROM wallet_jobs WHERE
                ((status='queued' AND available_at<=?) OR (status='running' AND lease_until<=?))
                AND (? IS NULL OR id=?) ORDER BY created_at,id LIMIT 1''',
                (tick, tick, job_id, job_id)).fetchone()
            if not row:
                return None
            db.execute('''UPDATE wallet_jobs SET status='running',attempts=attempts+1,
                claimed_by=?,lease_until=?,updated_at=? WHERE id=?''', (owner, tick+900, str(tick), row['id']))
            result = dict(row)
            result.update(claimed_by=owner, attempts=row['attempts']+1, lease_until=tick+900)
            return result

    def finish(self, job, status='done', error=None):
        tick = int(time.time())
        retry = status == 'queued'
        if retry and job['attempts'] >= 8:
            status = 'failed'
        with self.repo.transaction() as db:
            db.execute('''UPDATE wallet_jobs SET status=?,last_error=?,lease_until=0,
                available_at=?,updated_at=? WHERE id=? AND status='running' AND claimed_by=? AND lease_until=?''',
                (status, error, tick+min(3600, 60*2**min(job['attempts']-1, 6)) if retry else 0,
                 str(tick), job['id'], job['claimed_by'], job['lease_until']))
