"""Dispatcher único para trabajos persistidos; nunca adopta históricos al arrancar."""
import json
import os
import time
from uuid import uuid4

from domain.program import PlatformError
from repositories.jobs import Jobs, enqueue
from services.google_wallet import WalletError
from services.runtime import ProcessLock, build_id


class WalletWorker:
    def __init__(self, store, *, sync=None, campaigns=None):
        from services.wallet_sync import WalletSync
        from services.wallet_campaigns import WalletCampaigns
        self.store = store
        self.sync = sync or WalletSync(store)
        self.campaigns = campaigns or WalletCampaigns(store)
        self.jobs = Jobs(store.repo)
        self.owner = uuid4().hex

    def adopt_pending(self, limit=25):
        """Acción CLI explícita: registra hasta limit históricos; no envía aquí."""
        count = 0
        with self.store.repo.transaction() as db:
            rows = db.execute('''SELECT c.business_id,c.id FROM cards c JOIN businesses b ON b.id=c.business_id
                WHERE b.active=1 AND c.wallet_state IN ('pending','disabled')
                AND NOT EXISTS (SELECT 1 FROM wallet_jobs j WHERE j.business_id=c.business_id AND j.card_id=c.id AND j.kind='card' AND j.status IN ('queued','running')) LIMIT ?''', (limit,)).fetchall()
            for row in rows:
                enqueue(db, 'card', row['business_id'], cid=row['id'], key='adopt:'+uuid4().hex)
                count += 1
            rows = db.execute('''SELECT * FROM wallet_revocations r WHERE status='pending'
                AND NOT EXISTS (SELECT 1 FROM wallet_jobs j WHERE j.kind='revoke' AND j.card_id=r.card_id AND j.status IN ('queued','running')) LIMIT ?''', (limit-count,)).fetchall()
            for row in rows:
                enqueue(db, 'revoke', row['business_id'], cid=row['card_id'], key='adopt:'+uuid4().hex, payload={'revocation': row['id']})
                count += 1
            rows = db.execute('''SELECT r.* FROM wallet_recipients r JOIN wallet_campaigns c ON c.id=r.campaign_id
                WHERE c.confirmed_at IS NOT NULL AND r.status IN ('queued','sending','unknown')
                AND NOT EXISTS (SELECT 1 FROM wallet_jobs j WHERE j.kind='message' AND json_extract(j.payload,'$.recipient')=r.id AND j.status IN ('queued','running','uncertain')) LIMIT ?''', (limit-count,)).fetchall()
            for row in rows:
                enqueue(db, 'message', row['business_id'], cid=row['card_id'], key='adopt:'+uuid4().hex,
                        payload={'campaign': row['campaign_id'], 'recipient': row['id']})
                count += 1
        return count

    def run_once(self, *, job_id=None):
        job = self.jobs.claim(self.owner, job_id=job_id)
        if not job:
            return False
        try:
            status, error = self.dispatch(job)
        except (WalletError, PlatformError):
            status, error = 'queued', 'Proveedor o recurso temporalmente no disponible; revisar estado Wallet.'
        except Exception:
            # No guardar excepciones arbitrarias que pudieran contener secretos/payloads.
            status, error = 'queued', 'Fallo interno del worker; reintento acotado.'
        self.jobs.finish(job, status, error)
        return True

    def dispatch(self, job):
        bid, cid, kind = job['business_id'], job['card_id'], job['kind']
        payload = json.loads(job['payload'])
        with self.store.repo.read() as db:
            active = db.execute('SELECT active FROM businesses WHERE id=?', (bid,)).fetchone()
            card = db.execute('SELECT * FROM cards WHERE business_id=? AND id=?', (bid, cid)).fetchone() if cid else None
        if kind != 'revoke' and (not active or not active['active']):
            return 'cancelled', 'Negocio no disponible.'
        if kind == 'card':
            if not card:
                return 'cancelled', 'Tarjeta eliminada.'
            # Un trabajo atrasado proyecta siempre la versión vigente, nunca el snapshot viejo.
            result = self.sync.sync(bid, cid, force_program=payload.get('force_program', False))
            with self.store.repo.read() as db:
                current = db.execute('SELECT wallet_state FROM cards WHERE business_id=? AND id=?', (bid, cid)).fetchone()
            return ('done', None) if result and current and current['wallet_state'] == 'ready' else ('queued', 'Sincronización pendiente.')
        if kind == 'program':
            return ('done', None) if self.sync.sync(bid, force_program=payload.get('force_program', False)) else ('queued', 'Programa pendiente.')
        if kind == 'revoke':
            self.sync.revoke_pending(bid, revocation_id=payload['revocation'], limit=1)
            with self.store.repo.read() as db:
                row = db.execute('SELECT status FROM wallet_revocations WHERE business_id=? AND id=?', (bid, payload['revocation'])).fetchone()
            return ('done', None) if row and row['status'] == 'done' else ('queued', 'Baja pendiente.')
        if kind == 'message':
            with self.store.repo.read() as db:
                row = db.execute('''SELECT r.*,c.actor_id FROM wallet_recipients r JOIN wallet_campaigns c
                    ON c.id=r.campaign_id AND c.business_id=r.business_id
                    WHERE r.business_id=? AND r.campaign_id=? AND r.id=?''',
                    (bid, payload['campaign'], payload['recipient'])).fetchone()
            if not row:
                return 'cancelled', 'Destinatario eliminado.'
            if row['status'] in ('accepted', 'failed', 'skipped', 'expired'):
                return ('done' if row['status'] in ('accepted', 'expired') else 'failed'), None
            reconcile = payload.get('reconcile', False) or row['status'] in ('sending', 'unknown')
            if row['lease_until'] > int(time.time()):
                return 'queued', 'Lease de destinatario aún activo.'
            try:
                self.campaigns.deliver(bid, payload['campaign'], row['id'], row['actor_id'], reconcile=reconcile)
            except PlatformError:
                with self.store.repo.transaction() as db:
                    db.execute('''UPDATE wallet_recipients SET status=?,lease_until=0,error=?
                        WHERE id=? AND business_id=? AND status IN ('queued','sending','unknown')''',
                        ('unknown' if reconcile else 'failed', 'Permiso o configuración no disponible; requiere revisión.', row['id'], bid))
                return ('uncertain' if reconcile else 'failed'), 'Requiere revisión.'
            with self.store.repo.read() as db:
                result = db.execute('SELECT status FROM wallet_recipients WHERE id=? AND business_id=?', (row['id'], bid)).fetchone()
            if not result:
                return 'cancelled', 'Destinatario eliminado.'
            status = result['status']
            if status == 'unknown':
                return ('uncertain', 'No se reenvía automáticamente.') if reconcile else ('queued', 'Comprobar mediante GET; no reenviar.')
            return ('done', None) if status in ('accepted', 'expired') else ('failed', 'No enviado.')
        if kind == 'push':
            from services.push import PushCampaigns
            result = PushCampaigns(self.store).deliver(bid, payload['delivery'])
            if result in ('sent', 'gone', 'expired', 'cancelled'):
                return 'done', None
            if result == 'unknown':
                return 'uncertain', 'Resultado push incierto; no se reenvía automáticamente.'
            if result == 'failed':
                return 'failed', 'Aviso push rechazado; requiere revisión manual.'
            return 'queued', 'Aviso push pendiente.'
        if kind == 'cleanup':
            from services.push import PushCampaigns
            from services.wallet_campaigns import WalletCampaigns
            WalletCampaigns(self.store).expire(bid)
            PushCampaigns(self.store).expire(bid)
            return 'done', None
        return 'failed', 'Tipo de trabajo desconocido.'

    def run(self, stop, ready=None, parent_pid=None):
        with ProcessLock(self.store.repo.path, 'worker'):
            build = build_id()
            if ready:
                ready.send_bytes(b'ready')
                ready.close()
            try:
                last_tick = 0
                while not stop.is_set():
                    if parent_pid is not None and os.getppid() != parent_pid:
                        break
                    tick = time.time()
                    if tick - last_tick >= 30:
                        last_tick = tick
                        try:
                            self.store.loyalty().tick()
                        except PlatformError:
                            pass
                    with self.store.repo.transaction() as db:
                        db.execute('INSERT OR REPLACE INTO worker_heartbeats VALUES(?,?,?,?)',
                                   (self.owner, os.getpid(), build, int(time.time())))
                    if not self.run_once():
                        stop.wait(1)
            finally:
                with self.store.repo.transaction() as db:
                    db.execute('DELETE FROM worker_heartbeats WHERE id=?', (self.owner,))


def worker_main(config, stop, ready, parent_pid):
    import signal
    signal.signal(signal.SIGINT, signal.SIG_IGN)
    from services.platform_service import PlatformService
    WalletWorker(PlatformService(config.database, config)).run(stop, ready, parent_pid)


class WorkerProcess:
    """Hijo no daemon. El padre supervisa fallo y espera una salida limpia."""
    def __init__(self, config):
        import multiprocessing
        context = multiprocessing.get_context('spawn')
        self.stop_reader, self.stop_writer = context.Pipe(duplex=False)
        self.ready_reader, self.ready_writer = context.Pipe(duplex=False)
        self.process = context.Process(target=worker_main,
            args=(config, StopSignal(self.stop_reader), self.ready_writer, os.getpid()), name='reloyal-wallet-worker')
        self.stopped = False

    def start(self):
        self.process.start()
        self.stop_reader.close()
        self.ready_writer.close()
        try:
            started = self.ready_reader.poll(10) and self.ready_reader.recv_bytes() == b'ready'
        except EOFError:
            started = False
        finally:
            self.ready_reader.close()
        if not started or not self.process.is_alive():
            self.stop()
            raise ValueError('El worker no pudo arrancar; no se deja el servidor sin procesador de trabajos.')
        print(f'Worker Wallet: PID {self.process.pid} · outbox durable · sin adopción histórica', flush=True)

    def alive(self):
        return self.process.is_alive()

    def stop(self):
        if not self.stopped:
            self.stopped = True
            try:
                self.stop_writer.send_bytes(b'stop')
            except (BrokenPipeError, OSError):
                pass
            self.stop_writer.close()
        if self.process.pid is not None:
            self.process.join(35)
            if self.process.is_alive():
                self.process.terminate()
                self.process.join(5)
            if self.process.is_alive():
                self.process.kill()
                self.process.join()


class StopSignal:
    """Pipe sin mutex compartido: un hijo muerto no puede bloquear Event.set()."""
    def __init__(self, reader):
        self.reader, self.stopped = reader, False

    def is_set(self):
        if not self.stopped and self.reader.poll():
            try:
                self.reader.recv_bytes()
            except EOFError:
                pass
            self.stopped = True
        return self.stopped

    def wait(self, timeout):
        if not self.is_set():
            self.reader.poll(timeout)
        return self.is_set()
