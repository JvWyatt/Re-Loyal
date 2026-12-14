"""Mensajes del comercio: segmentación, selección y envío nativo por Google Wallet (`AddMessage`).

Cada mensaje se añade al objeto (pase) de cada cliente como un `Message` de Google Wallet:
aparece en el reverso/detalles de la tarjeta y, con `TEXT_AND_NOTIFY`, dispara la notificación
push nativa. No se usan las descripciones ni los campos de la tarjeta como sustituto.

Límites que se respetan (documentación oficial de Google Wallet):
- 3 mensajes con notificación por pase cada 24 h. Se cuenta antes de enviar; si el pase ya no tiene
  cupo, el mensaje se añade como `TEXT` (sin aviso) y se informa. Si Google devuelve
  `QuotaExceededException` se repite como `TEXT`.
- El pase debe estar guardado en una cuenta Google (`hasUsers`); el cliente debe tener las
  notificaciones de Wallet activadas para ver el aviso (no se puede comprobar desde el servidor).
- Un mensaje con resultado incierto nunca se reenvía: se comprueba con GET.

Mensaje temporal frente a información permanente
-------------------------------------------------
La información permanente de la tarjeta (módulos de texto, condiciones, reglas, saldo, título) la gestiona
`wallet_sync` y **nunca** se toca desde aquí. Los mensajes son temporales y se identifican con IDs propios
(`rl-<destinatario>`; el esquema anterior usaba el prefijo `reloyal-`). Cada pase tiene como máximo **un**
mensaje temporal activo: el envío nuevo se añade con `AddMessage` y, una vez aceptado, se retira
**solo** el mensaje propio anterior (por su ID, nunca por antigüedad). Un mensaje puede tener fecha de
caducidad y retirarse a mano. Las peticiones de retirada envían únicamente `{"messages": [...]}`.
El historial no se borra: cada destinatario conserva su estado y el motivo de retirada.

El envío por otros canales (WhatsApp, SMS) no existe todavía: `MessageProvider` es el contrato.
"""
import json
import re
import time
from datetime import date, datetime, timedelta, timezone
from typing import Protocol
from uuid import uuid4

from domain.program import PlatformError, text
from repositories.jobs import enqueue
from services.google_wallet import (GoogleWallet, WalletError, WalletMessageRejected,
                                    WalletMessageUncertain)

SEGMENTS = {
    'birthday': 'Cumpleaños',
    'near': 'Cerca de completar',
    'new': 'Clientes nuevos',
    'all': 'Todos',
}
SEGMENT_LABELS = dict(SEGMENTS, one='Individual', renewal='Nuevo programa')
# Opciones de cada segmento: (valor, etiqueta); la primera es la predeterminada.
OPTIONS = {
    'birthday': ('days', ((7, 'Próximos 7 días'), (30, 'Próximos 30 días'))),
    'near': ('remaining', ((1, 'Falta 1 sello'), (2, 'Faltan 2 o menos'), (3, 'Faltan 3 o menos'))),
    'new': ('days', ((7, 'Últimos 7 días'), (30, 'Últimos 30 días'))),
}
HEADER_MAX = 28   # Google recomienda títulos cortos; más se recorta en pantallas pequeñas.
MAX_BODY = 160
NOTIFY_LIMIT = 3  # avisos por pase y por 24 h
LEGACY_PREFIXES = ('reloyal-',)
RETIRED = {'replaced': 'sustituido por un mensaje nuevo', 'manual': 'retirado a mano', 'expired': 'caducado'}
STATUS = {'expired': 'Caducó sin enviarse', 'queued': 'En cola', 'sending': 'Enviando', 'accepted': 'Entregado a Wallet',
          'failed': 'No enviado', 'unknown': 'Por comprobar', 'skipped': 'Omitido', 'selected': 'Preparado'}


class MessageProvider(Protocol):
    """Contrato para un canal futuro (WhatsApp, SMS...). Debe devolver solo entregas reales."""

    def send(self, *, phone: str, body: str, idempotency_key: str) -> str: ...


def now():
    return datetime.now(timezone.utc).isoformat()


def next_birthday(born, today):
    """Próximo cumpleaños en o después de `today`. El 29 de febrero se celebra el 28 en años no bisiestos."""
    for year in (today.year, today.year + 1):
        try:
            candidate = born.replace(year=year)
        except ValueError:
            candidate = date(year, 2, 28)
        if candidate >= today:
            return candidate
    return date(today.year + 1, born.month, min(born.day, 28))


class Messaging:
    def __init__(self, store, wallet=None):
        self.store = store
        self.wallet = wallet or GoogleWallet(store.config)

    # ---- segmentación -------------------------------------------------
    @staticmethod
    def normalize(segment, value=None):
        """Segmento y opción válidos. Cualquier otro valor es un error, no un valor por defecto silencioso."""
        if segment not in SEGMENTS:
            raise PlatformError('Segmento de clientes inválido.')
        if segment == 'all':
            return segment, {}
        name, choices = OPTIONS[segment]
        allowed = [v for v, _ in choices]
        if value in (None, ''):
            value = allowed[0]
        try:
            value = int(value)
        except (TypeError, ValueError):
            raise PlatformError('Opción de segmento inválida.') from None
        if value not in allowed:
            raise PlatformError('Opción de segmento inválida.')
        return segment, {name: value}

    def quota_used(self, db, bid, ids=None):
        """Avisos (TEXT_AND_NOTIFY) ya enviados o en cola por pase en las últimas 24 h."""
        since = int(time.time()) - 86400
        rows = db.execute('''SELECT card_id,COUNT(*) FROM message_recipients WHERE business_id=? AND notify=1
            AND queued_at>? AND status IN ('queued','sending','accepted','unknown') GROUP BY card_id''', (bid, since))
        used = {cid: n for cid, n in rows}
        return used if ids is None else {cid: used.get(cid, 0) for cid in ids}

    def members(self, bid, segment, params, *, today=None):
        """Clientes del segmento, con motivo y disponibilidad en Google Wallet. Solo del comercio indicado."""
        segment, params = self.normalize(segment, next(iter(params.values()), None) if params else None)
        today = today or date.today()
        with self.store.repo.read() as db:
            rows = [dict(r) for r in db.execute(
                '''SELECT id,name,phone,stamps,goal,redeemed,birth_date,created_at,object_id,has_users,test_batch
                   FROM cards WHERE business_id=? ORDER BY name COLLATE NOCASE''', (bid,))]
            used = self.quota_used(db, bid)
        for row in rows:
            row['google'] = bool(row['object_id'] and row['has_users'] and not row['test_batch'])
            row['notify_left'] = max(0, NOTIFY_LIMIT - used.get(row['id'], 0))
        result = []
        if segment == 'all':
            result = [dict(r, reason='') for r in rows]
        elif segment == 'birthday':
            limit = params['days']
            for row in rows:
                if not row['birth_date']:
                    continue
                try:
                    born = date.fromisoformat(row['birth_date'])
                except ValueError:
                    continue
                when = next_birthday(born, today)
                delta = (when - today).days
                if delta <= limit:
                    row['reason'] = 'Hoy' if delta == 0 else when.strftime('%d/%m')
                    row['_order'] = delta
                    result.append(row)
            result.sort(key=lambda r: (r['_order'], r['name'].lower()))
        elif segment == 'near':
            limit = params['remaining']
            for row in rows:
                missing = row['goal'] - row['stamps']
                if not row['redeemed'] and 0 < row['stamps'] and 0 < missing <= limit:
                    row['reason'] = f"Falta {missing}" if missing == 1 else f"Faltan {missing}"
                    result.append(row)
            result.sort(key=lambda r: (r['goal'] - r['stamps'], r['name'].lower()))
        elif segment == 'new':
            cutoff = (datetime.now(timezone.utc) - timedelta(days=params['days'])).isoformat()
            result = [dict(r, reason=r['created_at'][:10]) for r in rows if r['created_at'] >= cutoff]
            result.sort(key=lambda r: r['created_at'], reverse=True)
        return result

    # ---- contenido ----------------------------------------------------
    @staticmethod
    def validate_message(header, body):
        header = text(header, 'Título', HEADER_MAX)
        body = text(' '.join((body or '').split()) if isinstance(body, str) else body, 'Mensaje', MAX_BODY)
        if re.search(r'<|>|://|www\.|mailto:|tel:', header + body, re.IGNORECASE):
            raise PlatformError('Usa texto simple, sin HTML ni enlaces: Google solo admite enlaces relacionados con el pase.')
        return header, body

    # ---- envío --------------------------------------------------------
    def _require_real(self):
        if self.store.config.mode != 'real':
            raise PlatformError('El envío por Google Wallet solo funciona con Wallet real configurado. '
                                'En modo local no se simulan envíos.')

    def preview(self, bid, ids, notify=True):
        """Resumen previo al envío: quién recibirá aviso, quién solo mensaje y quién se omite."""
        with self.store.repo.read() as db:
            cards = self.store._cards(db, bid, ids, strict=True)
            used = self.quota_used(db, bid, [c['id'] for c in cards])
            marks = ','.join('?' * len(cards)) or "''"
            replaced = {r[0] for r in db.execute(
                f'SELECT DISTINCT card_id FROM message_recipients WHERE business_id=? AND active=1 AND card_id IN ({marks})',
                [bid, *[c['id'] for c in cards]])}
        google = [c for c in cards if c['object_id'] and c['has_users'] and not c['test_batch']]
        with_notice = [c for c in google if notify and used[c['id']] < NOTIFY_LIMIT]
        return {'total': len(cards), 'send': len(google), 'notice': len(with_notice),
                'silent': len(google) - len(with_notice), 'skipped': len(cards) - len(google),
                'replaces': sum(c['id'] in replaced for c in google)}

    @staticmethod
    def expiry(value):
        """Caducidad opcional (YYYY-MM-DD, hasta el final de ese día). Devuelve (fecha ISO, época) o (None, None)."""
        value = (value or '').strip() if isinstance(value, str) or value is None else None
        if value is None:
            raise PlatformError('Caducidad inválida.')
        if not value:
            return None, None
        try:
            day = date.fromisoformat(value)
        except ValueError:
            raise PlatformError('Caducidad: introduce una fecha válida.') from None
        if day < date.today():
            raise PlatformError('La caducidad del mensaje debe ser hoy o una fecha futura.')
        return day.isoformat(), int(datetime.combine(day, datetime.max.time().replace(microsecond=0)).timestamp())

    def send(self, bid, actor_id, header, body, ids, *, segment='one', params=None, segment_size=None,
             notify=True, kind='message', token=None, expires_on=None):
        """Crea el mensaje y encola un envío por pase guardado. Idempotente por `token`."""
        self._require_real()
        header, body = self.validate_message(header, body)
        expires_on, expires_at = self.expiry(expires_on)
        ids = list(dict.fromkeys(ids))
        if not ids:
            raise PlatformError('Selecciona al menos un cliente.')
        draft = token or uuid4().hex
        tick = int(time.time())
        keys = []
        with self.store.repo.transaction() as db:
            self.store.authorize_operator(db, bid, actor_id)
            previous = db.execute('SELECT business_id FROM message_drafts WHERE id=?', (draft,)).fetchone()
            if previous:
                if previous['business_id'] != bid:
                    raise PlatformError('Mensaje no disponible.')
                return draft
            cards = self.store._cards(db, bid, ids, strict=True)
            used = self.quota_used(db, bid, ids)
            eligible = [c for c in cards if c['object_id'] and c['has_users'] and not c['test_batch']]
            if not eligible:
                raise PlatformError('Ningún cliente seleccionado tiene la tarjeta guardada en Google Wallet. '
                                    'No se envió nada.')
            db.execute('''INSERT INTO message_drafts(id,business_id,actor_id,segment,segment_params,body,status,
                segment_size,created_at,prepared_at,header,notify,kind,expires_on) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)''',
                       (draft, bid, actor_id, segment, json.dumps(params or {}), body, 'sent',
                        segment_size if segment_size is not None else len(cards), now(), now(), header,
                        int(notify), kind, expires_on))
            for card in cards:
                recipient = uuid4().hex
                if card in eligible:
                    planned = int(notify and used[card['id']] < NOTIFY_LIMIT)
                    db.execute('''INSERT INTO message_recipients(id,draft_id,business_id,card_id,status,message_id,
                        notify,queued_at,expires_at) VALUES(?,?,?,?,?,?,?,?,?)''',
                               (recipient, draft, bid, card['id'], 'queued', 'rl-' + recipient, planned, tick, expires_at))
                    keys.append('message:' + recipient)
                    enqueue(db, 'message', bid, cid=card['id'], key=keys[-1], payload={'recipient': recipient})
                else:
                    db.execute('''INSERT INTO message_recipients(id,draft_id,business_id,card_id,status,error,queued_at)
                        VALUES(?,?,?,?,?,?,?)''', (recipient, draft, bid, card['id'], 'skipped',
                                                   'La tarjeta no está guardada en Google Wallet.', tick))
        self._inline(keys)
        return draft

    def _inline(self, keys):
        """Solo en pruebas: procesa los trabajos con el transporte inyectado. En producción lo hace el worker."""
        if self.store.config.environment != 'test':
            return
        from services.wallet_worker import WalletWorker
        worker = WalletWorker(self.store)
        for key in keys:
            with self.store.repo.read() as db:
                row = db.execute('SELECT id FROM wallet_jobs WHERE dedupe_key=?', (key,)).fetchone()
            if row:
                worker.run_once(job_id=row['id'])

    def send_segment(self, bid, actor_id, segment, value, header, body, selected, *, notify=True, token=None,
                     expires_on=None):
        """Mensaje colectivo: la selección final debe salir del segmento vigente."""
        segment, params = self.normalize(segment, value)
        members = self.members(bid, segment, params)
        chosen = list(dict.fromkeys(selected))
        if not set(chosen) <= {m['id'] for m in members}:
            raise PlatformError('La lista cambió. Vuelve a elegir el segmento.')
        return self.send(bid, actor_id, header, body, chosen, segment=segment, params=params,
                         segment_size=len(members), notify=notify, token=token, expires_on=expires_on)

    def deliver(self, bid, recipient_id, *, reconcile=False):
        """Un destinatario. Devuelve (estado del trabajo, error) para el worker."""
        self._require_real()
        tick = int(time.time())
        with self.store.repo.transaction() as db:
            row = db.execute('''SELECT r.*,d.header,d.body,d.notify AS draft_notify FROM message_recipients r
                JOIN message_drafts d ON d.id=r.draft_id AND d.business_id=r.business_id
                WHERE r.business_id=? AND r.id=?''', (bid, recipient_id)).fetchone()
            if not row:
                return 'cancelled', 'Destinatario eliminado.'
            if reconcile:
                if row['status'] not in ('unknown', 'sending'):
                    return 'done', None
            elif row['status'] != 'queued':
                return 'done', None
            if row['lease_until'] > tick and not reconcile:
                return 'queued', 'Envío en curso.'
            if not reconcile and row['expires_at'] and row['expires_at'] <= tick:
                db.execute("UPDATE message_recipients SET status='expired',error=? WHERE id=?",
                           ('El mensaje caducó antes de enviarse.', recipient_id))
                return 'done', None
            card = db.execute('SELECT * FROM cards WHERE business_id=? AND id=?', (bid, row['card_id'])).fetchone()
            program = db.execute('SELECT class_id FROM programs WHERE business_id=?', (bid,)).fetchone()
            if not card or not card['object_id'] or not program or not program['class_id']:
                db.execute("UPDATE message_recipients SET status='failed',error=? WHERE id=?",
                           ('La tarjeta no tiene pase en Google Wallet.', recipient_id))
                return 'failed', 'Sin pase.'
            db.execute('''UPDATE message_recipients SET status='sending',lease_until=?,attempts=attempts+1,
                attempted_at=COALESCE(attempted_at,?) WHERE id=?''', (tick + 300, tick, recipient_id))
            # Solo mensajes propios y aún activos pueden liberar sitio si el pase llega al máximo de 10.
            owned = [{'id': r['message_id'], 'header': r['header'], 'body': r['body']} for r in db.execute(
                '''SELECT r.message_id,d.header,d.body FROM message_recipients r JOIN message_drafts d
                   ON d.id=r.draft_id WHERE r.business_id=? AND r.card_id=? AND r.active=1
                   AND r.id<>? AND r.message_id IS NOT NULL ORDER BY r.queued_at,r.id''',
                (bid, row['card_id'], recipient_id))]
            class_id, object_id, card_id = program['class_id'], card['object_id'], card['id']
        kind = 'TEXT_AND_NOTIFY' if row['notify'] else 'TEXT'
        status, error, result, silent = 'accepted', None, 'done', False
        try:
            outcome = self.wallet.message(class_id, object_id, card_id, row['message_id'], row['header'],
                                          row['body'], reconcile=reconcile, message_type=kind,
                                          owned_messages=owned, legacy_prefixes=LEGACY_PREFIXES)
            if outcome == 'absent':
                if row['attempted_at'] and tick - row['attempted_at'] > 600:
                    status, error, result = 'failed', 'Google no registró el mensaje. Puedes reintentarlo.', 'failed'
                else:
                    status, error, result = 'unknown', 'Aún no aparece en Google. Vuelve a comprobar en unos minutos.', 'uncertain'
            elif outcome == 'accepted_text':
                silent = True
                error = 'Sin aviso: el pase agotó su cupo de 3 avisos en 24 h. El mensaje está en los detalles.'
        except WalletMessageRejected as problem:
            status, error, result = 'failed', str(problem), 'failed'
        except WalletMessageUncertain:
            status, error, result = 'unknown', 'Resultado no confirmado. Usa «Comprobar»; no se reenvía solo.', 'uncertain'
        except WalletError as problem:
            attempts = row['attempts'] + 1
            if attempts >= 6:
                status, error, result = 'failed', f'Google no respondió tras {attempts} intentos: {problem}', 'failed'
            else:
                status, error, result = 'queued', str(problem), 'queued'
        keys = []
        with self.store.repo.transaction() as db:
            db.execute('''UPDATE message_recipients SET status=?,error=?,lease_until=0,
                notify=CASE WHEN ? THEN 0 ELSE notify END WHERE id=? AND business_id=?''',
                       (status, error, int(silent), recipient_id, bid))
            if status == 'accepted':
                keys = self._activate(db, bid, recipient_id)
        self._inline(keys)
        return result, error

    # ---- un solo mensaje temporal activo por tarjeta --------------------
    @staticmethod
    def _queue_retire(db, bid, row_id, card_id, reason):
        db.execute('''UPDATE message_recipients SET retire_pending=1,
            retired_reason=COALESCE(retired_reason,?) WHERE id=?''', (reason, row_id))
        key = f'retire:{row_id}:{uuid4().hex[:8]}'
        enqueue(db, 'message', bid, cid=card_id, key=key, payload={'recipient': row_id, 'retire': True})
        return key

    def _activate(self, db, bid, recipient_id):
        """El mensaje aceptado pasa a ser el activo del pase; el activo anterior se retira (solo él)."""
        row = db.execute('SELECT rowid AS rid,* FROM message_recipients WHERE business_id=? AND id=?',
                         (bid, recipient_id)).fetchone()
        others = db.execute('''SELECT rowid AS rid,* FROM message_recipients WHERE business_id=? AND card_id=? AND active=1
            AND id<>?''', (bid, row['card_id'], recipient_id)).fetchall()
        db.execute('UPDATE message_recipients SET active=1 WHERE id=?', (recipient_id,))
        keys = []
        # Orden de envío: instante de puesta en cola y, a igualdad, orden de creación.
        if any((o['queued_at'], o['rid']) > (row['queued_at'], row['rid']) for o in others):
            # Una comprobación tardía de un mensaje antiguo no puede desbancar a otro más reciente.
            keys.append(self._queue_retire(db, bid, recipient_id, row['card_id'], 'replaced'))
            return keys
        for other in others:
            if not other['retire_pending']:
                keys.append(self._queue_retire(db, bid, other['id'], other['card_id'], 'replaced'))
        return keys

    def retire_one(self, bid, recipient_id):
        """Retira de Google Wallet un mensaje propio concreto. Devuelve (estado del trabajo, error)."""
        self._require_real()
        with self.store.repo.read() as db:
            row = db.execute('SELECT * FROM message_recipients WHERE business_id=? AND id=?', (bid, recipient_id)).fetchone()
            card = db.execute('SELECT object_id FROM cards WHERE business_id=? AND id=?',
                              (bid, row['card_id'])).fetchone() if row else None
            program = db.execute('SELECT class_id FROM programs WHERE business_id=?', (bid,)).fetchone()
        if not row or not row['retire_pending']:
            return 'done', None
        try:
            if card and card['object_id'] and program and program['class_id']:
                self.wallet.remove_messages(program['class_id'], card['object_id'], row['card_id'],
                                            [row['message_id']])
        except WalletError as problem:
            return 'queued', str(problem)
        with self.store.repo.transaction() as db:
            db.execute('''UPDATE message_recipients SET active=0,retire_pending=0,retired_at=?
                WHERE business_id=? AND id=?''', (int(time.time()), bid, recipient_id))
        return 'done', None

    def retire(self, bid, actor_id, *, recipient=None, draft=None, card=None):
        """Retirada manual del mensaje activo de un destinatario, de todo un envío o de una tarjeta."""
        self._require_real()
        keys = []
        with self.store.repo.transaction() as db:
            self.store.authorize_operator(db, bid, actor_id)
            where, value = (('id', recipient) if recipient else ('draft_id', draft) if draft else ('card_id', card))
            rows = db.execute(f'SELECT * FROM message_recipients WHERE business_id=? AND {where}=? AND active=1',
                              (bid, value)).fetchall()
            if not rows:
                raise PlatformError('No hay ningún mensaje activo que retirar.')
            for row in rows:
                if row['retire_pending']:
                    # Reintento de una retirada que no se confirmó.
                    keys.append(self._queue_retire(db, bid, row['id'], row['card_id'], row['retired_reason'] or 'manual'))
                else:
                    keys.append(self._queue_retire(db, bid, row['id'], row['card_id'], 'manual'))
        self._inline(keys)
        return len(keys)

    def expire_due(self, bid=None):
        """Caducidad: retira los mensajes activos vencidos y descarta los que vencieron sin enviarse."""
        tick = int(time.time())
        keys = []
        with self.store.repo.transaction() as db:
            clause, extra = (' AND business_id=?', (bid,)) if bid else ('', ())
            db.execute(f"""UPDATE message_recipients SET status='expired',error='El mensaje caducó antes de enviarse.'
                WHERE status='queued' AND expires_at IS NOT NULL AND expires_at<=?{clause}""", (tick, *extra))
            for row in db.execute(f'''SELECT * FROM message_recipients WHERE active=1 AND retire_pending=0
                AND expires_at IS NOT NULL AND expires_at<=?{clause}''', (tick, *extra)).fetchall():
                keys.append(self._queue_retire(db, row['business_id'], row['id'], row['card_id'], 'expired'))
        self._inline(keys)
        return len(keys)

    def retry(self, bid, actor_id, recipient_id):
        """Reintenta un envío fallido con un identificador de mensaje nuevo (el anterior no llegó)."""
        self._require_real()
        key = 'message-retry:' + uuid4().hex
        with self.store.repo.transaction() as db:
            self.store.authorize_operator(db, bid, actor_id)
            row = db.execute('SELECT * FROM message_recipients WHERE business_id=? AND id=?', (bid, recipient_id)).fetchone()
            if not row or row['status'] != 'failed':
                raise PlatformError('Solo se pueden reintentar los envíos fallidos.')
            used = self.quota_used(db, bid, [row['card_id']])[row['card_id']]
            draft = db.execute('SELECT notify FROM message_drafts WHERE id=?', (row['draft_id'],)).fetchone()
            db.execute('''UPDATE message_recipients SET status='queued',error=NULL,message_id=?,notify=?,queued_at=?,
                lease_until=0,attempted_at=NULL,attempts=0 WHERE id=?''',
                       ('rl-' + uuid4().hex, int(bool(draft['notify']) and used < NOTIFY_LIMIT), int(time.time()), recipient_id))
            enqueue(db, 'message', bid, cid=row['card_id'], key=key, payload={'recipient': recipient_id})
        self._inline([key])

    def reconcile(self, bid, actor_id, recipient_id):
        """Comprueba (solo GET) un envío de resultado incierto."""
        self._require_real()
        key = 'message-check:' + uuid4().hex
        with self.store.repo.transaction() as db:
            self.store.authorize_operator(db, bid, actor_id)
            row = db.execute('SELECT status,card_id FROM message_recipients WHERE business_id=? AND id=?',
                             (bid, recipient_id)).fetchone()
            if not row or row['status'] not in ('unknown', 'sending'):
                raise PlatformError('Este envío no necesita comprobación.')
            enqueue(db, 'message', bid, cid=row['card_id'], key=key,
                    payload={'recipient': recipient_id, 'reconcile': True})
        self._inline([key])

    # ---- consulta -----------------------------------------------------
    def history(self, bid, *, limit=15, offset=0):
        with self.store.repo.read() as db:
            rows = [dict(r) for r in db.execute('''SELECT d.*,COUNT(r.id) AS recipients,
                COALESCE(SUM(r.status='accepted'),0) AS accepted,
                COALESCE(SUM(r.status='accepted' AND r.notify=1),0) AS notified,
                COALESCE(SUM(r.status IN ('queued','sending')),0) AS pending,
                COALESCE(SUM(r.status='failed'),0) AS failed,
                COALESCE(SUM(r.status='unknown'),0) AS unknown,
                COALESCE(SUM(r.status='skipped'),0) AS skipped,
                COALESCE(SUM(r.active=1 AND r.retire_pending=0),0) AS active,
                COALESCE(SUM(r.active=0 AND r.retired_reason IS NOT NULL),0) AS retired
                FROM message_drafts d LEFT JOIN message_recipients r ON r.draft_id=d.id
                WHERE d.business_id=? GROUP BY d.id ORDER BY d.created_at DESC LIMIT ? OFFSET ?''', (bid, limit, offset))]
        for row in rows:
            row['segment_label'] = SEGMENT_LABELS.get(row['segment'], row['segment'])
        return rows

    def count(self, bid):
        with self.store.repo.read() as db:
            return db.execute('SELECT COUNT(*) FROM message_drafts WHERE business_id=?', (bid,)).fetchone()[0]

    def draft(self, bid, draft_id):
        with self.store.repo.read() as db:
            draft = db.execute('SELECT * FROM message_drafts WHERE business_id=? AND id=?', (bid, draft_id)).fetchone()
            if not draft:
                raise PlatformError('Mensaje no disponible.')
            recipients = [dict(r) for r in db.execute('''SELECT r.*,c.name,c.phone FROM message_recipients r
                JOIN cards c ON c.business_id=r.business_id AND c.id=r.card_id
                WHERE r.business_id=? AND r.draft_id=? ORDER BY c.name COLLATE NOCASE''', (bid, draft_id))]
        draft = dict(draft)
        draft['segment_label'] = SEGMENT_LABELS.get(draft['segment'], draft['segment'])
        for r in recipients:
            if r['status'] != 'accepted':
                r['lifecycle'] = ''
            elif r['active'] and r['retire_pending']:
                r['lifecycle'] = 'Retirando…'
            elif r['active']:
                r['lifecycle'] = 'Activo en la tarjeta'
            elif r['retired_reason']:
                r['lifecycle'] = 'Retirado: ' + RETIRED.get(r['retired_reason'], r['retired_reason'])
            else:
                r['lifecycle'] = 'Reemplazado'
        counts = {key: sum(r['status'] == key for r in recipients) for key in STATUS}
        return draft, recipients, dict(counts, pending=counts['queued'] + counts['sending'],
                                       notified=sum(r['status'] == 'accepted' and r['notify'] for r in recipients),
                                       active=sum(bool(r['active']) and not r['retire_pending'] for r in recipients),
                                       retiring=sum(bool(r['active']) and bool(r['retire_pending']) for r in recipients),
                                       retired=sum(not r['active'] and bool(r['retired_reason']) for r in recipients))

    def for_customer(self, bid, cid, limit=5):
        with self.store.repo.read() as db:
            return [dict(r) for r in db.execute('''SELECT d.id,d.header,d.body,d.created_at,d.expires_on,r.id AS recipient,
                r.status,r.notify,r.error,r.active,r.retire_pending,r.retired_reason
                FROM message_recipients r JOIN message_drafts d ON d.id=r.draft_id
                WHERE r.business_id=? AND r.card_id=? ORDER BY d.created_at DESC LIMIT ?''', (bid, cid, limit))]
