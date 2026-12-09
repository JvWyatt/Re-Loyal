"""Segmentar, revisar, confirmar. Outbox auditable, sin promesas de entrega push."""
import re
import time
import hashlib
import json
from datetime import datetime, timezone

from domain.program import PlatformError, text
from services.google_wallet import GoogleWallet, WalletError, WalletMessageRejected
from services.platform_service import now, uid
from repositories.jobs import enqueue

SEGMENTS = {'eq': 'Igual a', 'gt': 'Mayor que', 'lt': 'Menor que', 'between': 'Entre'}
STATUS = {'draft': 'Por confirmar', 'queued': 'Pendiente', 'sending': 'Procesando',
          'accepted': 'Aceptado por Google', 'unknown': 'Resultado incierto',
          'failed': 'No enviado', 'skipped': 'Omitido', 'expired': 'Caducado'}


class WalletCampaigns:
    def __init__(self, store):
        self.store = store
        self.wallet = GoogleWallet(store.config)

    def criteria(self, bid, comparison='eq', amount='', maximum='', query='', wallet='all'):
        with self.store.repo.read() as db:
            program = db.execute('SELECT published,draft FROM programs WHERE business_id=?', (bid,)).fetchone()
            if not program:
                raise PlatformError('Programa no disponible.')
            published = bool(program['published'])
            goal = json.loads(program['published'] or program['draft'])['goal']
        if comparison not in SEGMENTS:
            raise PlatformError('Filtro de clientes inválido.')
        if wallet not in ('all', 'saved', 'not_saved'):
            raise PlatformError('Filtro de Google Wallet inválido.')
        if comparison == 'between' and amount == '' and maximum != '':
            raise PlatformError('Introduce el mínimo y el máximo del rango.')
        def number(value):
            if not re.fullmatch(r'[0-9]+', str(value)) or not 0 <= int(value) <= goal:
                raise PlatformError(f'Usa números enteros entre 0 y {goal}.')
            return int(value)
        low = number(amount) if amount != '' else None
        high = number(maximum) if comparison == 'between' and low is not None else None
        if high is not None and low > high:
            raise PlatformError('El mínimo no puede superar al máximo.')
        return dict(comparison=comparison, amount=low, maximum=high, query=query.strip()[:100], goal=goal,
                    published=published, wallet=wallet)

    def matching(self, bid, criteria):
        low, high, comparison = criteria['amount'], criteria['maximum'], criteria['comparison']
        rows = self.store.cards(bid, criteria['query'])
        wallet = criteria.get('wallet', 'all')
        if wallet != 'all':
            rows = [c for c in rows if bool(c['has_users']) == (wallet == 'saved')]
        if low is None:
            return rows
        return [c for c in rows if not c['redeemed'] and (
            comparison == 'eq' and c['goal'] - c['stamps'] == low or
            comparison == 'gt' and c['goal'] - c['stamps'] > low or
            comparison == 'lt' and c['goal'] - c['stamps'] < low or
            comparison == 'between' and low <= c['goal'] - c['stamps'] <= high)]

    def segment(self, bid, comparison='eq', amount='', query='', maximum='', wallet='all'):
        return self.matching(bid, self.criteria(bid, comparison, amount, maximum, query, wallet))

    @staticmethod
    def fingerprint(cards):
        return hashlib.sha256(json.dumps(sorted(c['id'] for c in cards)).encode()).hexdigest()

    @staticmethod
    def eligible(card):
        return bool(card['has_users'])

    @staticmethod
    def authorize(db, bid, actor):
        from services.platform_service import PlatformService
        PlatformService.authorize_operator(db, bid, actor)

    @staticmethod
    def validate_message(header, body):
        header = text(header, 'Título', 28)
        body = text(' '.join(body.split()) if isinstance(body, str) else body, 'Mensaje', 160)
        if re.search(r'<|>|://|www\.|mailto:|tel:', header + body, re.IGNORECASE):
            raise PlatformError('Usa texto simple, sin HTML ni enlaces, relacionado con tu programa.')
        return header, body

    @staticmethod
    def blockers(card):
        reasons = []
        if not card['has_users']:
            reasons.append('Google no ha confirmado el pase guardado')
        return reasons

    def prepare(self, bid, actor, ids, header, body, *, campaign_id=None, message_type='TEXT_AND_NOTIFY'):
        if self.store.config.mode != 'real':
            raise PlatformError('Los mensajes Wallet necesitan modo REAL. DEMO no simula envíos.')
        header, body = self.validate_message(header, body)
        if message_type not in ('TEXT','TEXT_AND_NOTIFY'):
            raise PlatformError('Selecciona mensaje silencioso o mensaje con aviso.')
        ids = list(dict.fromkeys(ids))
        if not ids:
            raise PlatformError('Selecciona al menos un cliente.')
        with self.store.repo.transaction() as db:
            self.authorize(db, bid, actor)
            cards = [self.store._card(db, bid, cid) for cid in ids]
            if not all(self.eligible(card) for card in cards):
                raise PlatformError('Solo puedes enviar a pases Google guardados.')
            if any(not card['object_id'] for card in cards):
                raise PlatformError('Falta el identificador Google del pase guardado. No se puede dirigir el mensaje.')
            campaign = campaign_id or uid()
            existing = db.execute('SELECT * FROM wallet_campaigns WHERE id=?', (campaign,)).fetchone()
            if existing:
                previous = {r[0] for r in db.execute('SELECT card_id FROM wallet_recipients WHERE campaign_id=?', (campaign,))}
                if (existing['business_id'] != bid or existing['actor_id'] != actor
                        or existing['header'] != header or existing['body'] != body or previous != set(ids)
                        or existing['message_type'] != message_type):
                    raise PlatformError('Esta revisión ya se utilizó. Vuelve a Clientes para preparar otro mensaje.')
                return campaign
            db.execute('INSERT INTO wallet_campaigns(id,business_id,actor_id,header,body,created_at,message_type) VALUES(?,?,?,?,?,?,?)',
                       (campaign, bid, actor, header, body, now(), message_type))
            for card in cards:
                db.execute('''INSERT INTO wallet_recipients(id,campaign_id,business_id,card_id,object_id)
                    VALUES(?,?,?,?,?)''', (uid(), campaign, bid, card['id'], card['object_id']))
        return campaign

    def campaign(self, bid, campaign):
        with self.store.repo.read() as db:
            row = db.execute('SELECT * FROM wallet_campaigns WHERE business_id=? AND id=?', (bid, campaign)).fetchone()
            if not row:
                raise PlatformError('Mensaje no disponible.')
            recipients = [dict(r) for r in db.execute('''SELECT r.*,c.name FROM wallet_recipients r
                JOIN cards c ON c.id=r.card_id AND c.business_id=r.business_id
                WHERE r.business_id=? AND r.campaign_id=? ORDER BY r.id''', (bid, campaign))]
            return dict(row), recipients

    def confirm(self, bid, actor, campaign, *, background=False):
        if self.store.config.mode != 'real':
            raise PlatformError('Envío bloqueado en DEMO.')
        with self.store.repo.transaction() as db:
            self.authorize(db, bid, actor)
            row = db.execute('SELECT * FROM wallet_campaigns WHERE business_id=? AND id=?', (bid, campaign)).fetchone()
            if not row:
                raise PlatformError('Mensaje no disponible.')
            if not row['confirmed_at']:
                db.execute('UPDATE wallet_campaigns SET confirmed_at=? WHERE business_id=? AND id=?', (now(), bid, campaign))
                db.execute("UPDATE wallet_recipients SET status='queued' WHERE business_id=? AND campaign_id=? AND status='draft'",
                           (bid, campaign))
                for recipient in db.execute('SELECT id,card_id FROM wallet_recipients WHERE business_id=? AND campaign_id=?', (bid, campaign)).fetchall():
                    enqueue(db, 'message', bid, cid=recipient['card_id'], key='message:'+recipient['id'],
                            payload={'campaign': campaign, 'recipient': recipient['id']})
        # Solo tests explícitos usan el mismo dispatcher en línea, con transporte inyectado.
        if not background and self.store.config.environment == 'test':
            self.process(bid, campaign, actor)

    def process(self, bid, campaign, actor):
        from services.wallet_worker import WalletWorker
        with self.store.repo.read() as db:
            jobs = [r[0] for r in db.execute("SELECT id FROM wallet_jobs WHERE business_id=? AND kind='message' AND json_extract(payload,'$.campaign')=? AND status='queued'", (bid, campaign))]
        worker = WalletWorker(self.store, campaigns=self)
        for job in jobs:
            worker.run_once(job_id=job)

    def request_reconcile(self, bid, campaign, recipient_id, actor):
        key = 'reconcile:'+uid()
        with self.store.repo.transaction() as db:
            self.authorize(db, bid, actor)
            row = db.execute('SELECT status FROM wallet_recipients WHERE business_id=? AND campaign_id=? AND id=?', (bid, campaign, recipient_id)).fetchone()
            if not row:
                raise PlatformError('Destinatario no disponible.')
            if row['status'] not in ('sending', 'unknown'):
                return
            enqueue(db, 'message', bid, key=key,
                    payload={'campaign': campaign, 'recipient': recipient_id, 'reconcile': True})
        if self.store.config.environment == 'test':
            from services.wallet_worker import WalletWorker
            with self.store.repo.read() as db:
                job = db.execute('SELECT id FROM wallet_jobs WHERE dedupe_key=?', (key,)).fetchone()[0]
            WalletWorker(self.store, campaigns=self).run_once(job_id=job)

    @staticmethod
    def summary(recipients):
        counts = {status: sum(r['status'] == status for r in recipients) for status in STATUS}
        if counts['queued'] or counts['sending']:
            label = 'En proceso'
        elif counts['unknown']:
            label = 'Resultado incierto' if not counts['accepted'] else 'Resultado parcial con envíos inciertos'
        elif counts['accepted'] == len(recipients) and recipients:
            label = 'Envío aceptado por Google'
        elif counts['accepted']:
            label = 'Envío parcial'
        elif counts['draft']:
            label = 'Por confirmar'
        else:
            label = 'Envío fallido'
        return dict(label=label, counts=counts, pending=bool(counts['queued'] or counts['sending']))

    def deliver(self, bid, campaign, recipient_id, actor, *, reconcile=False):
        if self.store.config.mode != 'real':
            raise PlatformError('Envío bloqueado en DEMO.')
        tick = int(time.time())
        with self.store.repo.transaction() as db:
            self.authorize(db, bid, actor)
            recipient = db.execute('SELECT * FROM wallet_recipients WHERE business_id=? AND campaign_id=? AND id=?',
                                   (bid, campaign, recipient_id)).fetchone()
            content = db.execute('SELECT * FROM wallet_campaigns WHERE business_id=? AND id=? AND confirmed_at IS NOT NULL',
                                 (bid, campaign)).fetchone()
            if not recipient or not content or recipient['lease_until'] > tick:
                return
            if reconcile:
                if recipient['status'] not in ('unknown', 'sending'):
                    return
            elif recipient['status'] != 'queued':
                return
            if not reconcile and content['expires_at']:
                expires = datetime.fromisoformat(content['expires_at'])
                if expires.tzinfo is None:
                    expires = expires.replace(tzinfo=timezone.utc)
                if expires <= datetime.now(timezone.utc):
                    db.execute("UPDATE wallet_recipients SET status='expired',lease_until=0,error=NULL WHERE id=?",
                               (recipient_id,))
                    return
            card = self.store._card(db, bid, recipient['card_id'])
            if card['object_id'] != recipient['object_id']:
                db.execute('UPDATE wallet_recipients SET status=?,error=? WHERE id=?',
                           ('unknown' if reconcile else 'skipped', 'La identidad del pase cambió; requiere revisión', recipient_id))
                return
            if not reconcile and not self.eligible(card):
                db.execute("UPDATE wallet_recipients SET status='skipped',error='Pase no guardado' WHERE id=?", (recipient_id,))
                return
            program = db.execute('SELECT class_id FROM programs WHERE business_id=?', (bid,)).fetchone()
            if not program or not program['class_id'] or not recipient['object_id'].startswith(self.store.config.issuer + '.'):
                raise PlatformError('Configuración del emisor no compatible con el pase.')
            if not reconcile:
                quota = db.execute('''SELECT COUNT(*) FROM wallet_recipients r JOIN wallet_campaigns c ON c.id=r.campaign_id
                    WHERE r.card_id=? AND r.attempted_at>? AND c.message_type='TEXT_AND_NOTIFY'
                    AND r.status IN ('sending','accepted','unknown')''', (card['id'], tick - 86400)).fetchone()[0]
                uncertain = db.execute('''SELECT 1 FROM wallet_recipients WHERE card_id=?
                    AND status IN ('sending','unknown') AND (attempted_at>? OR lease_until>?)''',
                                       (card['id'], tick - 86400, tick)).fetchone()
                if (content['message_type'] == 'TEXT_AND_NOTIFY' and quota >= 3) or uncertain:
                    db.execute("UPDATE wallet_recipients SET status='failed',error='Límite diario o envío previo pendiente de comprobar' WHERE id=?", (recipient_id,))
                    return
            db.execute("UPDATE wallet_recipients SET status='sending',lease_until=?,attempted_at=COALESCE(attempted_at,?) WHERE id=?",
                        (tick + 300, tick, recipient_id))
            owned_messages = [{'id':'reloyal-'+r['id'],'header':r['header'],'body':r['body']} for r in db.execute('''SELECT r.id,c.header,c.body FROM wallet_recipients r
                JOIN wallet_campaigns c ON c.id=r.campaign_id AND c.business_id=r.business_id
                WHERE r.business_id=? AND r.card_id=? AND r.id<>? AND c.confirmed_at<=?
                AND r.status IN ('accepted','unknown','sending')''',
                (bid, card['id'], recipient_id, content['confirmed_at']))]
        try:
            status = self.wallet.message(program['class_id'], recipient['object_id'], recipient['card_id'],
                                         'reloyal-' + recipient_id, content['header'], content['body'], reconcile=reconcile,
                                         message_type=content['message_type'], owned_messages=owned_messages)
            error = None if status == 'accepted' else 'No aparece confirmado en Google. No se reenvía para evitar duplicados.'
        except WalletMessageRejected as problem:
            status, error = 'failed', str(problem)
        except WalletError as problem:
            status, error = 'unknown', str(problem)
        # Un crash conserva sending + lease; se comprueba sin reenviar a ciegas.
        with self.store.repo.transaction() as db:
            db.execute('UPDATE wallet_recipients SET status=?,error=?,lease_until=0 WHERE id=? AND business_id=?',
                       (status, error, recipient_id, bid))

    def history(self, bid, *, limit=20, offset=0):
        with self.store.repo.read() as db:
            return [dict(r) for r in db.execute('''SELECT c.*,COUNT(r.id) AS recipients,
                SUM(r.status='accepted') AS accepted FROM wallet_campaigns c
                JOIN wallet_recipients r ON r.campaign_id=c.id
                WHERE c.business_id=? GROUP BY c.id ORDER BY c.created_at DESC LIMIT ? OFFSET ?''', (bid,limit,offset))]

    def expire(self, bid=None, at=None):
        """Caducidad opcional: solo afecta destinatarios aún no intentados."""
        from datetime import datetime, timezone
        iso = (at or datetime.now(timezone.utc)).isoformat()
        params = (iso, bid) if bid else (iso,)
        clause = ' AND r.business_id=?' if bid else ''
        with self.store.repo.transaction() as db:
            rows = db.execute(f'''SELECT r.id FROM wallet_recipients r
                JOIN wallet_campaigns c ON c.id=r.campaign_id AND c.business_id=r.business_id
                WHERE r.status IN ('draft','queued') AND c.expires_at IS NOT NULL AND c.expires_at<=?{clause}''',
                params).fetchall()
            for row in rows:
                db.execute("UPDATE wallet_recipients SET status='expired' WHERE id=?", (row['id'],))
        return len(rows)
