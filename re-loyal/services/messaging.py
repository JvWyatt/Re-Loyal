"""Mensajes del comercio: segmentación, selección de destinatarios y borradores.

Es una estructura propia: no usa la descripción ni los módulos de la tarjeta de Wallet.
El envío real no existe todavía. `Messaging.send` deja el mensaje en estado «prepared» y
devuelve `delivered=False` mientras no haya un `MessageProvider` conectado; nunca simula
una entrega. Para conectar WhatsApp u otro canal basta con implementar `MessageProvider`
y pasarlo a `Messaging(store, provider=...)`.
"""
import json
from datetime import date, datetime, timedelta, timezone
from typing import Protocol
from uuid import uuid4

from domain.program import PlatformError, text

SEGMENTS = {
    'birthday': 'Cumpleaños',
    'near': 'Cerca de completar',
    'new': 'Clientes nuevos',
    'all': 'Todos',
}
# Opciones de cada segmento: (valor, etiqueta); la primera es la predeterminada.
OPTIONS = {
    'birthday': ('days', ((7, 'Próximos 7 días'), (30, 'Próximos 30 días'))),
    'near': ('remaining', ((1, 'Falta 1 sello'), (2, 'Faltan 2 o menos'), (3, 'Faltan 3 o menos'))),
    'new': ('days', ((7, 'Últimos 7 días'), (30, 'Últimos 30 días'))),
}
MAX_BODY = 500


class MessageProvider(Protocol):
    """Contrato para un canal real (WhatsApp, SMS...). Debe devolver solo entregas reales."""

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
    def __init__(self, store, provider=None):
        self.store = store
        self.provider = provider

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

    def members(self, bid, segment, params, *, today=None):
        """Clientes del segmento, con el motivo que los incluye. Solo del comercio indicado."""
        segment, params = self.normalize(segment, next(iter(params.values()), None) if params else None)
        today = today or date.today()
        with self.store.repo.read() as db:
            rows = [dict(r) for r in db.execute(
                '''SELECT id,name,phone,stamps,goal,redeemed,birth_date,created_at FROM cards
                   WHERE business_id=? ORDER BY name COLLATE NOCASE''', (bid,))]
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

    # ---- borradores ---------------------------------------------------
    @staticmethod
    def validate_body(body):
        body = (body or '').strip()
        if not body:
            raise PlatformError('Escribe el mensaje.')
        if len(body) > MAX_BODY or any(ord(c) < 32 and c not in '\n\r\t' for c in body):
            raise PlatformError(f'El mensaje admite hasta {MAX_BODY} caracteres.')
        return body

    def prepare(self, bid, actor_id, segment, value, body, selected, *, today=None):
        """Guarda el mensaje con su selección final. La selección debe salir del segmento actual."""
        body = self.validate_body(body)
        segment, params = self.normalize(segment, value)
        members = self.members(bid, segment, params, today=today)
        allowed = {m['id'] for m in members}
        chosen = list(dict.fromkeys(selected))
        if not chosen:
            raise PlatformError('Selecciona al menos un cliente.')
        if not set(chosen) <= allowed:
            raise PlatformError('La lista cambió. Vuelve a elegir el segmento.')
        draft_id = uuid4().hex
        with self.store.repo.transaction() as db:
            self.store.authorize_operator(db, bid, actor_id)
            db.execute('''INSERT INTO message_drafts(id,business_id,actor_id,segment,segment_params,body,status,
                segment_size,created_at,prepared_at) VALUES(?,?,?,?,?,?,?,?,?,?)''',
                       (draft_id, bid, actor_id, segment, json.dumps(params), body, 'prepared',
                        len(members), now(), now()))
            for cid in chosen:
                db.execute('INSERT INTO message_recipients(id,draft_id,business_id,card_id) VALUES(?,?,?,?)',
                           (uuid4().hex, draft_id, bid, cid))
        return draft_id

    def send(self, bid, actor_id, draft_id):
        """Envía un borrador preparado. Sin proveedor no entrega nada y lo informa."""
        if self.provider is None:
            return {'delivered': False,
                    'reason': 'El envío por WhatsApp todavía no está conectado. No se envió nada.'}
        raise NotImplementedError('Conectar el proveedor: recorrer message_recipients y llamar provider.send.')

    def history(self, bid, limit=10):
        with self.store.repo.read() as db:
            rows = [dict(r) for r in db.execute('''SELECT d.*,(SELECT COUNT(*) FROM message_recipients r
                WHERE r.draft_id=d.id) AS recipients FROM message_drafts d WHERE d.business_id=?
                ORDER BY d.created_at DESC LIMIT ?''', (bid, limit))]
        for row in rows:
            row['segment_label'] = SEGMENTS.get(row['segment'], row['segment'])
        return rows
