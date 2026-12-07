"""Contrato outbox para futuros proveedores. Ningún envío externo implementado."""
from typing import Protocol

TEMPLATES = {
    'welcome_v1': 'Bienvenido a {program}. Tu tarjeta: {card_url}',
    'stamp_v1': 'Recibiste un sello: {balance}/{goal}. Faltan {remaining}.',
    'reward_earned_v1': '¡Completaste tu tarjeta! Tu recompensa: {reward}.',
    'redeem_v1': 'Recompensa entregada. Gracias por visitar {business}.',
    'reminder_v1': 'Tu próxima recompensa te espera en {business}.',
    'near_reward_v1': 'Solo faltan {remaining} sellos para {reward}.',
    'promotion_v1': '{promotion}',
}


class NotificationProvider(Protocol):
    """Un futuro adaptador debe validar opt-in, plantilla y ventana antes de enviar.

    Devolver el ID real del proveedor. Nunca implementar un éxito ficticio.
    El worker debe usar idempotency_key, lease, backoff y notification_attempts;
    callbacks firmados del proveedor permitirán distinguir sent/delivered/failed.
    """
    def send(self, *, phone: str, template_id: str, parameters: dict, idempotency_key: str) -> str: ...


def ensure_templates(db, bid):
    for name, body in TEMPLATES.items():
        db.execute('INSERT OR IGNORE INTO message_templates(business_id,name,body) VALUES(?,?,?)',
                   (bid, name, body))


def enqueue(db, identifier, event_id, bid, cid, kind):
    ensure_templates(db, bid)
    eligible = db.execute('''SELECT 1 FROM cards c JOIN businesses b ON b.id=c.business_id
        WHERE c.id=? AND c.business_id=? AND c.marketing=1 AND b.communications=1''', (cid, bid)).fetchone()
    # Plantillas locales no son plantillas aprobadas por Meta. Sin proveedor,
    # incluso un cliente con consentimiento queda bloqueado, nunca enviado.
    db.execute('INSERT INTO notifications(id,event_id,template,status) VALUES(?,?,?,?)',
               (identifier, event_id, kind + '_v1', 'blocked_provider' if eligible else 'blocked_consent'))
