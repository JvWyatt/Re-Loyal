"""Web Push PWA opcional. No es Google Wallet ni usa el consentimiento del pase."""
import base64
import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse
from uuid import uuid4

from cryptography.hazmat.primitives import serialization

from domain.program import PlatformError, text

# Solo servicios push públicos conocidos; nunca endpoints arbitrarios (SSRF).
TRUSTED_HOSTS = ('fcm.googleapis.com', 'android.googleapis.com',
                 'updates.push.services.mozilla.com', 'push.services.mozilla.com',
                 'web.push.apple.com')
MAX_SUBSCRIPTION = 8000


def uid():
    return uuid4().hex


def stamp():
    return datetime.now(timezone.utc).isoformat()


def _b64decode(value):
    try:
        return base64.urlsafe_b64decode(value + '=' * (-len(value) % 4))
    except (ValueError, TypeError):
        return b''


def endpoint_allowed(endpoint):
    try:
        parsed = urlparse(endpoint)
    except ValueError:
        return False
    host = (parsed.hostname or '').lower()
    return (parsed.scheme == 'https' and host and not parsed.username and not parsed.password
            and (host in TRUSTED_HOSTS or host.endswith('.notify.windows.com')
                 or host.endswith('.push.apple.com')))


def subscription_hash(endpoint):
    return hashlib.sha256(endpoint.encode()).hexdigest()


def subscription(value):
    """Valida y normaliza la suscripción; no acepta campos extra ni endpoints privados."""
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except ValueError:
            raise PlatformError('Suscripción push inválida.') from None
    if not isinstance(value, dict):
        raise PlatformError('Suscripción push inválida.')
    endpoint = value.get('endpoint', '')
    keys = value.get('keys')
    if not isinstance(endpoint, str) or len(endpoint) > 2048 or not endpoint_allowed(endpoint):
        raise PlatformError('El endpoint push no pertenece a un servicio confiable.')
    if not isinstance(keys, dict):
        raise PlatformError('Suscripción push sin claves.')
    p256dh, auth = keys.get('p256dh', ''), keys.get('auth', '')
    if not all(isinstance(item, str) and 8 <= len(item) <= 200 for item in (p256dh, auth)):
        raise PlatformError('Claves push inválidas.')
    if len(_b64decode(p256dh)) != 65 or _b64decode(p256dh)[:1] != b'\x04':
        raise PlatformError('Clave pública push inválida.')
    if len(_b64decode(auth)) != 16:
        raise PlatformError('Secreto push inválido.')
    normal = {'endpoint': endpoint, 'keys': {'p256dh': p256dh, 'auth': auth}}
    if len(json.dumps(normal)) > MAX_SUBSCRIPTION:
        raise PlatformError('Suscripción push demasiado grande.')
    return normal


def vapid_public(path):
    from py_vapid import Vapid
    path = Path(path)
    if not path.is_file() or path.is_symlink():
        return ''
    try:
        return base64.urlsafe_b64encode(Vapid.from_file(str(path)).public_key.public_bytes(
            serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint
        )).rstrip(b'=').decode()
    except (OSError, ValueError, TypeError):
        return ''


def ensure_vapid(path):
    """Inicialización local explícita; nunca se ejecuta sola en producción."""
    path = Path(path)
    if path.is_file() and not path.is_symlink():
        return vapid_public(path)
    from py_vapid import Vapid
    vapid = Vapid()
    vapid.generate_keys()
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = None
    try:
        import os
        fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    except FileExistsError:
        return vapid_public(path)
    finally:
        if fd is not None:
            os.close(fd)
    vapid.save_key(str(path))
    path.chmod(0o600)
    return vapid_public(path)


def readiness(config):
    if not config.push_enabled:
        return {'ready': False, 'reason': 'Las notificaciones de la app no están activadas.'}
    if not config.public_base.startswith('https://'):
        return {'ready': False, 'reason': 'Push requiere PUBLIC_BASE_URL HTTPS.'}
    if not re.fullmatch(r'mailto:[^@\s]+@[^@\s]+|https://[^\s]+', config.vapid_subject or ''):
        return {'ready': False, 'reason': 'Configura PWA_VAPID_SUBJECT (mailto: o HTTPS).'}
    key = vapid_public(config.vapid_file)
    if not key:
        return {'ready': False, 'reason': 'Falta la clave VAPID local. Ejecuta python app.py --init-push.'}
    return {'ready': True, 'public_key': key, 'reason': ''}


def send(config, target, payload):
    if not readiness(config)['ready']:
        raise PlatformError('Push no configurado.')
    from pywebpush import WebPushException, webpush
    try:
        webpush(subscription_info=target, data=json.dumps(payload, ensure_ascii=False),
                vapid_private_key=str(config.vapid_file),
                vapid_claims={'sub': config.vapid_subject}, timeout=15)
        return 'sent'
    except WebPushException as error:
        status = getattr(getattr(error, 'response', None), 'status_code', None)
        if status in (404, 410):
            return 'gone'
        raise PlatformError('El servicio push rechazó el aviso; se reintentará sin mostrar detalles.') from None
    except Exception:
        raise PlatformError('No se pudo entregar el aviso push; se reintentará.') from None


class PushCampaigns:
    def __init__(self, store):
        self.store = store

    def subscribe(self, bid, card_id, value):
        """Alta/actualización autenticada de un dispositivo; endpoints no confiables se rechazan."""
        normal = subscription(value)
        digest = subscription_hash(normal['endpoint'])
        with self.store.repo.transaction() as db:
            self.store._card(db, bid, card_id)
            db.execute('''INSERT INTO push_subscriptions(id,business_id,card_id,endpoint_hash,subscription,created_at)
                VALUES(?,?,?,?,?,?) ON CONFLICT(card_id,endpoint_hash) DO UPDATE SET subscription=excluded.subscription''',
                (uid(), bid, card_id, digest, json.dumps(normal), stamp()))
        return digest

    def unsubscribe(self, bid, card_id, endpoint):
        digest = subscription_hash(endpoint)
        with self.store.repo.transaction() as db:
            self.store._card(db, bid, card_id)
            db.execute('''DELETE FROM push_deliveries WHERE subscription_id IN
                (SELECT id FROM push_subscriptions WHERE business_id=? AND card_id=? AND endpoint_hash=?)''',
                (bid, card_id, digest))
            db.execute('DELETE FROM push_subscriptions WHERE business_id=? AND card_id=? AND endpoint_hash=?',
                       (bid, card_id, digest))

    def has_subscription(self, bid, card_id):
        with self.store.repo.read() as db:
            return bool(db.execute('SELECT 1 FROM push_subscriptions WHERE business_id=? AND card_id=? LIMIT 1',
                                   (bid, card_id)).fetchone())

    def recipients(self, bid):
        with self.store.repo.read() as db:
            return [dict(row) for row in db.execute('''SELECT DISTINCT c.id,c.name FROM cards c
                JOIN push_subscriptions s ON s.business_id=c.business_id AND s.card_id=c.id
                WHERE c.business_id=? ORDER BY c.name''', (bid,))]

    def validate_message(self, header, body):
        header, body = text(header, 'Título', 80), text(body, 'Mensaje', 500)
        return header, body

    def prepare(self, bid, actor, header, body, expires_at, card_ids=None, campaign_id=None):
        self.store.business(bid)
        header, body = self.validate_message(header, body)
        allowed = {row['id'] for row in self.recipients(bid)}
        ids = sorted(allowed if card_ids is None else (set(card_ids) & allowed))
        if not ids:
            raise PlatformError('No hay clientes con notificaciones de la app activadas.')
        try:
            expires = datetime.fromisoformat(expires_at)
            if expires.tzinfo is None:
                expires = expires.replace(tzinfo=timezone.utc)
        except (ValueError, TypeError):
            raise PlatformError('Fecha de caducidad inválida.') from None
        if expires <= datetime.now(timezone.utc):
            raise PlatformError('La caducidad debe ser futura.')
        cid = campaign_id or uid()
        with self.store.repo.transaction() as db:
            self.store.authorize_operator(db, bid, actor)
            existing = db.execute('SELECT id FROM push_campaigns WHERE id=? AND business_id=?',
                                  (cid, bid)).fetchone()
            if existing:
                return cid
            db.execute('''INSERT INTO push_campaigns(id,business_id,actor_id,header,body,created_at,expires_at)
                VALUES(?,?,?,?,?,?,?)''', (cid, bid, actor, header, body, stamp(), expires.isoformat()))
            for card_id in ids:
                recipient = uid()
                db.execute('''INSERT INTO push_recipients(id,campaign_id,business_id,card_id)
                    VALUES(?,?,?,?)''', (recipient, cid, bid, card_id))
                for row in db.execute('''SELECT id FROM push_subscriptions
                    WHERE business_id=? AND card_id=?''', (bid, card_id)).fetchall():
                    db.execute('''INSERT INTO push_deliveries(id,recipient_id,subscription_id)
                        VALUES(?,?,?)''', (uid(), recipient, row['id']))
        return cid

    def campaign(self, bid, campaign_id):
        with self.store.repo.read() as db:
            row = db.execute('SELECT * FROM push_campaigns WHERE id=? AND business_id=?',
                             (campaign_id, bid)).fetchone()
            if not row:
                raise PlatformError('Campaña push no disponible.')
            deliveries = [dict(item) for item in db.execute('''SELECT d.*,r.card_id,r.status AS recipient_status,
                s.endpoint_hash FROM push_deliveries d JOIN push_recipients r ON r.id=d.recipient_id
                JOIN push_subscriptions s ON s.id=d.subscription_id
                WHERE r.campaign_id=? AND r.business_id=?''', (campaign_id, bid)).fetchall()]
            return dict(row), deliveries

    def confirm(self, bid, actor, campaign_id):
        content, deliveries = self.campaign(bid, campaign_id)
        queued = 0
        with self.store.repo.transaction() as db:
            self.store.authorize_operator(db, bid, actor)
            db.execute('UPDATE push_campaigns SET confirmed_at=COALESCE(confirmed_at,?) WHERE id=? AND business_id=?',
                       (stamp(), campaign_id, bid))
            from repositories.jobs import enqueue
            for delivery in deliveries:
                if delivery['status'] in ('sent', 'gone', 'expired'):
                    continue
                enqueue(db, 'push', bid, key='push:' + delivery['id'], payload={'delivery': delivery['id']})
                queued += 1
            db.execute('''UPDATE push_recipients SET status='queued'
                WHERE campaign_id=? AND business_id=? AND status='draft' AND EXISTS
                (SELECT 1 FROM push_deliveries d WHERE d.recipient_id=push_recipients.id AND d.status='queued')''',
                (campaign_id, bid))
        return queued

    def deliver(self, bid, delivery_id):
        with self.store.repo.read() as db:
            row = db.execute('''SELECT d.*,r.card_id,r.status AS recipient_status,c.header,c.body,c.expires_at
                FROM push_deliveries d JOIN push_recipients r ON r.id=d.recipient_id
                JOIN push_campaigns c ON c.id=r.campaign_id
                WHERE d.id=? AND r.business_id=?''', (delivery_id, bid)).fetchone()
            if not row:
                return 'cancelled'
            subscription_row = db.execute('SELECT subscription FROM push_subscriptions WHERE id=?',
                                          (row['subscription_id'],)).fetchone()
        if row['status'] in ('sent', 'gone', 'failed', 'expired'):
            return row['status']
        if datetime.fromisoformat(row['expires_at']) <= datetime.now(timezone.utc):
            with self.store.repo.transaction() as db:
                db.execute("UPDATE push_deliveries SET status='expired' WHERE id=?", (delivery_id,))
            return 'expired'
        try:
            result = send(self.store.config, json.loads(subscription_row['subscription']), {
                'title': row['header'], 'body': row['body'],
                'url': f'/p/{self.store.business(bid)["slug"]}/card', 'tag': row['id']})
        except PlatformError:
            with self.store.repo.transaction() as db:
                db.execute("UPDATE push_deliveries SET status='failed' WHERE id=?", (delivery_id,))
            return 'failed'
        with self.store.repo.transaction() as db:
            db.execute('UPDATE push_deliveries SET status=? WHERE id=?', (result, delivery_id))
            if result == 'gone':
                db.execute('DELETE FROM push_subscriptions WHERE id=?', (row['subscription_id'],))
            self._refresh_recipient(db, row['recipient_id'])
        return result

    @staticmethod
    def _refresh_recipient(db, recipient_id):
        db.execute('''UPDATE push_recipients SET status=(
            SELECT CASE WHEN SUM(status='sent')>0 THEN 'sent'
                WHEN SUM(status='queued')>0 THEN 'queued'
                WHEN SUM(status='expired')>0 THEN 'expired' ELSE 'failed' END
            FROM push_deliveries WHERE recipient_id=?) WHERE id=?''', (recipient_id, recipient_id))

    def expire(self, bid=None, at=None):
        """Marca como caducados los avisos aún no enviados; nunca reenvía ni borra historial."""
        at = at or datetime.now(timezone.utc)
        iso = at.isoformat()
        with self.store.repo.transaction() as db:
            params = (iso, bid) if bid else (iso,)
            clause = ' AND r.business_id=?' if bid else ''
            rows = db.execute(f'''SELECT d.id,d.recipient_id FROM push_deliveries d
                JOIN push_recipients r ON r.id=d.recipient_id
                JOIN push_campaigns c ON c.id=r.campaign_id
                WHERE d.status='queued' AND c.expires_at<=?{clause}''', params).fetchall()
            touched = set()
            for row in rows:
                db.execute("UPDATE push_deliveries SET status='expired' WHERE id=?", (row['id'],))
                touched.add(row['recipient_id'])
            for recipient_id in touched:
                self._refresh_recipient(db, recipient_id)
        return len(rows)
