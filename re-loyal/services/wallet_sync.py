"""Outbox persistente con leases y control optimista de versión."""
import json
import re
import time

from domain.program import PlatformError
from services.google_wallet import GoogleWallet, WalletError
from services.jwt_service import save_link
from services.platform_service import now
from services.wallet_design import MAPPER_VERSION
from repositories.jobs import enqueue
from uuid import uuid4


class WalletSync:
    def __init__(self, store):
        self.store, self.config = store, store.config
        self.wallet = GoogleWallet(self.config)

    def request_sync(self, bid, cid=None, *, force_program=False):
        if self.config.mode != 'real':
            return False
        key = 'manual:'+uuid4().hex
        with self.store.repo.transaction() as db:
            if cid:
                self.store._card(db, bid, cid)
            enqueue(db, 'card' if cid else 'program', bid, cid=cid,
                    key=key, payload={'force_program': force_program})
        self._inline_test_job(key)
        return True

    def request_refresh(self, bid):
        if self.config.mode != 'real':
            return
        keys = ['refresh:'+uuid4().hex]
        with self.store.repo.transaction() as db:
            enqueue(db, 'program', bid, key=keys[0], payload={'force_program': True})
            for card in db.execute('SELECT id FROM cards WHERE business_id=? AND test_batch IS NULL', (bid,)).fetchall():
                keys.append('refresh-card:'+uuid4().hex)
                enqueue(db, 'card', bid, cid=card['id'], key=keys[-1])
        for key in keys:
            self._inline_test_job(key)

    def request_revocations(self, bid):
        if self.config.mode != 'real':
            return
        keys = []
        with self.store.repo.transaction() as db:
            for row in db.execute("SELECT id,card_id FROM wallet_revocations WHERE business_id=? AND status='pending'", (bid,)).fetchall():
                keys.append('manual-revoke:'+uuid4().hex)
                enqueue(db, 'revoke', bid, cid=row['card_id'], key=keys[-1],
                        payload={'revocation': row['id']})
        for key in keys:
            self._inline_test_job(key)

    def _inline_test_job(self, key):
        if self.config.environment == 'test':
            from services.wallet_worker import WalletWorker
            with self.store.repo.read() as db:
                job = db.execute('SELECT id FROM wallet_jobs WHERE dedupe_key=?', (key,)).fetchone()[0]
            WalletWorker(self.store, sync=self).run_once(job_id=job)

    def public_image(self, uri):
        if uri.startswith('https://'):
            return uri
        base = self.config.asset_base or (self.config.public_base if self.config.public_base.startswith('https://') else '')
        if not base:
            raise WalletError('La imagen del negocio necesita URL HTTPS pública para Google Wallet.')
        return base + uri

    def sync(self, bid, cid=None, *, force_program=False):
        if self.config.mode != 'real':
            return False
        tick = int(time.time())
        # Serialización por programa; evita PATCHs concurrentes que reviertan progreso.
        with self.store.repo.transaction() as db:
            business = db.execute('SELECT * FROM businesses WHERE id=? AND active=1', (bid,)).fetchone()
            if not business:
                raise PlatformError('Negocio no disponible.')
            p = db.execute('SELECT * FROM programs WHERE business_id=?', (bid,)).fetchone()
            if not p or not p['published']:
                return False
            if cid and db.execute('SELECT 1 FROM cards WHERE business_id=? AND id=? AND test_batch IS NOT NULL',
                                  (bid, cid)).fetchone():
                return True  # datos de prueba: nunca se envían a Google
            if p['lease_until'] > tick:
                return False
            identifiers_valid = (re.fullmatch(r'[0-9]+', self.config.issuer)
                                 and re.fullmatch(r'[A-Za-z0-9_.-]{1,80}', self.config.suffix))
            if not identifiers_valid:
                message = 'Emisor o sufijo Wallet inválidos. No se reservaron IDs.'
                db.execute('UPDATE programs SET wallet_error=? WHERE business_id=?', (message, bid))
                if cid:
                    db.execute("UPDATE cards SET wallet_state='pending',wallet_error=? WHERE business_id=? AND id=?",
                               (message, bid, cid))
                return False
            class_id = p['class_id'] or f'{self.config.issuer}.{self.config.suffix}-program-{bid}'
            if not class_id.startswith(self.config.issuer + '.'):
                raise WalletError('El emisor cambió. No se reemplazaron los IDs existentes.')
            db.execute('UPDATE programs SET class_id=?,lease_until=? WHERE business_id=?',
                       (class_id, tick + 600, bid))
            program, revision = json.loads(p['published']), p['revision']
        program_ready = False
        try:
            logo = self.public_image(program['logo'])
            program = dict(program)
            if program.get('hero'):
                program['hero'] = self.public_image(program['hero'])
            if program.get('reward_image'):
                program['wallet_reward_image'] = self.public_image(program['reward_image'])
            if not self.config.diagnostic(logo=logo)['ready']:
                raise WalletError('Configuración REAL incompleta. Usa --check-wallet y revisa las imágenes públicas.')
            digest = f'{MAPPER_VERSION}:{revision}'
            if force_program or p['wallet_revision'] != revision or p['wallet_digest'] != digest:
                self.wallet.sync_program(class_id, program, logo)
                with self.store.repo.transaction() as db:
                    db.execute('UPDATE programs SET wallet_revision=?,wallet_digest=?,wallet_error=NULL WHERE business_id=?',
                                (revision, digest, bid))
                    if p['wallet_digest'] != digest:
                        # La plantilla/diseño cambió: las tarjetas ya emitidas se actualizan solas.
                        db.execute("UPDATE cards SET wallet_state='pending',next_attempt=0 WHERE business_id=? "
                                   "AND test_batch IS NULL AND object_id IS NOT NULL AND id!=?", (bid, cid or ''))
            program_ready = True
            if not cid:
                return True
            with self.store.repo.transaction() as db:
                card = self.store._card(db, bid, cid)
                from services.loyalty_programs import economic
                object_program = dict(program)
                object_program.update(economic(self.store.loyalty().terms(db, card)))
                object_program['goal'] = card['goal']
                oid = card['object_id'] or f'{self.config.issuer}.card-{cid}'
                if not oid.startswith(self.config.issuer + '.'):
                    raise WalletError('El emisor cambió. No se reemplazó el objeto.')
                db.execute("UPDATE cards SET object_id=?,wallet_state='pending' WHERE business_id=? AND id=?",
                           (oid, bid, cid))
            account, _ = self.wallet.load_credentials()
            try:
                save_link(account, oid, self.config.origins)
            except Exception:
                raise WalletError('No se pudo firmar el enlace Wallet. No se creó el objeto.') from None
            # Sellos gráficos: arte público e inmutable por condiciones y saldo, sin PII.
            api_base = self.config.asset_base or (self.config.public_base if self.config.public_base.startswith('https://') else '')
            terms_id = card.get('terms_id')
            if api_base and terms_id:
                balance = min(card['stamps'], card['goal'])
                # `r` versiona la imagen: Google cachea por URL y el diseño cambia sin cambiar las condiciones.
                hero = f'{api_base}/art/terms/{terms_id}/{balance}.png?r={revision}-{MAPPER_VERSION}'
            elif api_base:
                balance = min(card['stamps'], program['goal'])
                hero = f'{api_base}/art/{bid}/{revision}/{balance}.png'
            else:
                hero = ''
            public_url = (self.config.public_base + '/p/' + business['slug'] if self.config.public_base else '')
            saved = self.wallet.sync_card(class_id, oid, card, object_program, hero, public_url)
            with self.store.repo.transaction() as db:
                db.execute('''UPDATE cards SET wallet_version=?,wallet_state=CASE WHEN version=?
                    AND (SELECT revision FROM programs WHERE business_id=?)=? THEN 'ready'
                    ELSE 'pending' END,wallet_error=NULL,has_users=?,last_sync=?,attempts=0,next_attempt=0
                    WHERE business_id=? AND id=?''', (card['version'], card['version'], bid, revision, int(saved), now(), bid, cid))
            return True
        except (WalletError, PlatformError) as error:
            with self.store.repo.transaction() as db:
                if not program_ready:
                    db.execute('UPDATE programs SET wallet_error=? WHERE business_id=?', (str(error), bid))
                if cid:
                    row = db.execute('SELECT attempts FROM cards WHERE business_id=? AND id=?', (bid, cid)).fetchone()
                    delay = min(3600, 60 * 2 ** min(row['attempts'] if row else 0, 6))
                    db.execute('''UPDATE cards SET wallet_state='pending',wallet_error=?,attempts=attempts+1,
                        next_attempt=? WHERE business_id=? AND id=?''', (str(error), tick + delay, bid, cid))
            return False
        finally:
            with self.store.repo.transaction() as db:
                db.execute('UPDATE programs SET lease_until=0 WHERE business_id=?', (bid,))

    def link(self, bid, cid):
        card = self.store.card(bid, cid)
        if self.config.mode != 'real' or not card['object_id'] or card['wallet_state'] != 'ready':
            return None
        account, _ = self.wallet.load_credentials()
        try:
            return save_link(account, card['object_id'], self.config.origins)
        except Exception:
            raise WalletError('No se pudo preparar el enlace de Wallet.') from None

    def queue_stale_programs(self):
        """Encola la actualización de las clases y pases emitidos con una plantilla o revisión anterior.

        Lo llama el worker al arrancar (un cambio de plantilla solo llega con código nuevo). Claves
        deterministas: repetir el arranque no duplica trabajos. Nunca incluye datos de prueba."""
        if self.config.mode != 'real':
            return 0
        queued = 0
        with self.store.repo.transaction() as db:
            programs = db.execute('''SELECT p.business_id,p.revision,p.wallet_digest FROM programs p
                JOIN businesses b ON b.id=p.business_id WHERE p.published IS NOT NULL AND p.class_id IS NOT NULL
                AND b.active=1''').fetchall()
            for program in programs:
                bid, digest = program['business_id'], f"{MAPPER_VERSION}:{program['revision']}"
                if program['wallet_digest'] == digest:
                    continue
                enqueue(db, 'program', bid, key=f'template:{bid}:{digest}', payload={'force_program': True})
                queued += 1
                for card in db.execute('''SELECT id FROM cards WHERE business_id=? AND test_batch IS NULL
                        AND object_id IS NOT NULL''', (bid,)).fetchall():
                    enqueue(db, 'card', bid, cid=card['id'], key=f"template:{card['id']}:{digest}")
                    queued += 1
        return queued

    def pending(self, limit=25):
        if self.config.mode != 'real':
            return 0
        with self.store.repo.read() as db:
            rows = db.execute('''SELECT c.business_id,c.id FROM cards c JOIN businesses b ON b.id=c.business_id
                WHERE c.wallet_state IN ('pending','disabled') AND c.next_attempt<=? AND b.active=1
                AND c.test_batch IS NULL ORDER BY c.created_at LIMIT ?''', (int(time.time()), limit)).fetchall()
        revoked = self.revoke_pending(limit=limit)
        return revoked + sum(bool(self.sync(r['business_id'], r['id'])) for r in rows)

    def refresh_program(self, bid):
        if self.config.mode != 'real':
            return 0
        if not self.sync(bid, force_program=True):
            return 0
        count = 0
        # Solo identificadores: las tarjetas de prueba nunca se emiten a Google.
        with self.store.repo.read() as db:
            rows = db.execute('''SELECT id FROM cards WHERE business_id=? AND test_batch IS NULL
                AND wallet_state IN ('pending','disabled')''', (bid,)).fetchall()
        for row in rows:
            count += bool(self.sync(bid, row['id']))
        return count

    def revoke_pending(self, bid=None, *, limit=25, revocation_id=None):
        if self.config.mode != 'real':
            return 0
        tick = int(time.time())
        with self.store.repo.read() as db:
            rows = db.execute('''SELECT * FROM wallet_revocations WHERE status='pending'
                AND (? IS NULL OR business_id=?) AND (? IS NOT NULL OR next_attempt<=?)
                AND (? IS NULL OR id=?) LIMIT ?''',
                (bid, bid, bid, tick, revocation_id, revocation_id, limit)).fetchall()
        completed = 0
        for row in rows:
            tick = int(time.time())
            with self.store.repo.transaction() as db:
                program = db.execute('SELECT lease_until FROM programs WHERE business_id=?', (row['business_id'],)).fetchone()
                if program and program['lease_until'] > tick:
                    continue
                db.execute('UPDATE programs SET lease_until=? WHERE business_id=?', (tick+600, row['business_id']))
            try:
                if not row['object_id'].startswith(self.config.issuer + '.'):
                    raise WalletError('El emisor cambió; revisa la baja del pase original.')
                self.wallet.revoke(row['class_id'], row['object_id'], row['card_id'])
                with self.store.repo.transaction() as db:
                    db.execute("UPDATE wallet_revocations SET status='done',error=NULL WHERE id=?", (row['id'],))
                completed += 1
            except WalletError as problem:
                with self.store.repo.transaction() as db:
                    db.execute('''UPDATE wallet_revocations SET error=?,attempts=attempts+1,next_attempt=? WHERE id=?''',
                               (str(problem), tick + min(3600, 60 * 2 ** min(row['attempts'], 6)), row['id']))
            finally:
                with self.store.repo.transaction() as db:
                    db.execute('UPDATE programs SET lease_until=0 WHERE business_id=?', (row['business_id'],))
        return completed
