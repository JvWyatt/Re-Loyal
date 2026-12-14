"""Renovación de programa («Nuevo programa»): premio, promoción, sellos y vigencia nuevos.

A diferencia de una edición ordinaria del editor (que solo afecta a tarjetas nuevas y deja terminar
el ciclo de las que están en curso), una renovación **reinicia colectivamente los sellos**:

- Se crean condiciones nuevas e inmutables (`loyalty_terms`) y cada tarjeta empieza un ciclo nuevo en 0.
- Los clientes y su historial no se tocan: el ciclo anterior se archiva (`card_archive`).
- Las recompensas ya ganadas y sin canjear se conservan (`earned_rewards`) y siguen siendo canjeables.
- Las tarjetas de Google Wallet se actualizan sobre el mismo objeto (mismo QR e ID) mediante la cola
  `wallet_jobs`: el cliente no tiene que descargar nada. Si una actualización falla se reintenta con
  espera creciente y puede reintentarse a mano desde el programa.
- Opcionalmente se anuncia la promoción con un mensaje nativo de Google Wallet (`TEXT_AND_NOTIFY`).
"""
import json
import time
from datetime import date
from uuid import uuid4

from domain.program import PlatformError, program_expired, valid_until, validate_program
from services.loyalty_programs import economic
from services.messaging import Messaging

LABELS = (('reward', 'Premio'), ('conditions', 'Promoción'), ('goal', 'Sellos para el premio'),
          ('valid_until', 'Vigencia'))


def _shown(key, value):
    if key == 'valid_until':
        return date.fromisoformat(value).strftime('%d/%m/%Y') if value else 'Sin caducidad'
    if key == 'goal':
        return f'{value} sellos'
    return value or '—'


class Renewals:
    def __init__(self, store):
        self.store = store

    def defaults(self, bid):
        draft = self.store.program(bid)
        published = self.store.program(bid, True)
        expired = program_expired(published)
        return {'reward': published['reward'], 'conditions': published['conditions'], 'goal': published['goal'],
                'valid_until': '' if expired else published.get('valid_until', ''),
                'expired': expired, 'has_draft_changes': validate_program(draft, strict=False)
                != validate_program(published, strict=False)}

    def build(self, bid, form):
        """Programa nuevo = último borrador guardado + los cuatro campos de la renovación."""
        base = dict(self.store.program(bid))
        try:
            goal = int(form.get('goal', ''))
        except (TypeError, ValueError):
            raise PlatformError('Indica cuántos sellos hacen falta para el premio.') from None
        base.update(reward=(form.get('reward') or '').strip(), conditions=(form.get('conditions') or '').strip(),
                    goal=goal, valid_until=valid_until(form.get('valid_until', '')))
        if base['valid_until'] and base['valid_until'] < date.today().isoformat():
            raise PlatformError('La vigencia debe ser una fecha futura o quedar vacía (sin caducidad).')
        return validate_program(base)

    def impact(self, bid):
        with self.store.repo.read() as db:
            rows = [dict(r) for r in db.execute('''SELECT c.id,c.name,c.stamps,c.goal,c.redeemed,c.has_users,c.object_id,
                c.test_batch,(SELECT COUNT(*) FROM earned_rewards r WHERE r.business_id=c.business_id
                AND r.card_id=c.id AND r.status='pending') AS pending
                FROM cards c WHERE c.business_id=? ORDER BY c.stamps DESC,c.name COLLATE NOCASE''', (bid,))]
        for row in rows:
            row['reward_waiting'] = bool(row['pending'] or (row['stamps'] >= row['goal'] and not row['redeemed']))
            row['progress'] = row['stamps'] > 0
        return {'total': len(rows), 'with_progress': sum(r['progress'] for r in rows),
                'rewards_kept': sum(r['reward_waiting'] for r in rows),
                'in_wallet': sum(bool(r['object_id'] and not r['test_batch']) for r in rows),
                'announce': sum(bool(r['object_id'] and r['has_users'] and not r['test_batch']) for r in rows),
                'clients': [r for r in rows if r['progress'] or r['reward_waiting']]}

    def review(self, bid, form):
        new = self.build(bid, form)
        old = self.store.program(bid, True)
        changes = [(label, _shown(key, old.get(key, '')),
                    _shown(key, new.get(key, ''))) for key, label in LABELS
                   if (old.get(key, '') or '') != (new.get(key, '') or '')]
        design = validate_program(self.store.program(bid), strict=False) != validate_program(old, strict=False)
        return {'new': new, 'old': old, 'changes': changes, 'impact': self.impact(bid), 'design_pending': design,
                'same': not changes}

    def announcement(self, form):
        if form.get('announce') != 'yes':
            return None
        Messaging.expiry(form.get('announce_until', ''))
        return Messaging.validate_message(form.get('header'), form.get('body'))

    def apply(self, bid, actor_id, form, token):
        """Aplica la renovación una sola vez por `token` (reenviar el formulario no la repite)."""
        new = self.build(bid, form)
        message = self.announcement(form)
        impact = self.impact(bid)
        operation = token or uuid4().hex
        with self.store.repo.transaction() as db:
            self.store.authorize_operator(db, bid, actor_id)
            before = db.execute('SELECT terms_id FROM programs WHERE business_id=?', (bid,)).fetchone()
            applied = self.store._publish(db, bid, new, policy='reset', actor=actor_id, operation=operation,
                                          reason=(new['conditions'][:60] or new['reward']))
            if not applied:
                return {'applied': False, 'impact': impact, 'message': None}
            db.execute('UPDATE programs SET draft=? WHERE business_id=?', (json.dumps(new), bid))
            after = db.execute('SELECT terms_id FROM programs WHERE business_id=?', (bid,)).fetchone()
            db.execute('''INSERT INTO program_renewals(id,business_id,actor_id,created_at,name,previous_terms_id,terms_id,
                affected,with_progress,rewards_kept) VALUES(?,?,?,?,?,?,?,?,?,?)''',
                       (operation, bid, actor_id, time.strftime('%Y-%m-%dT%H:%M:%S+00:00', time.gmtime()), new['reward'],
                        before['terms_id'], after['terms_id'], impact['total'], impact['with_progress'],
                        impact['rewards_kept']))
        sent = note = None
        if message:
            try:
                ids = [c['id'] for c in self.store.cards(bid)]
                sent = Messaging(self.store).send(bid, actor_id, message[0], message[1], ids, segment='renewal',
                                                  kind='renewal', token=operation + '-msg',
                                                  expires_on=form.get('announce_until', ''))
                with self.store.repo.transaction() as db:
                    db.execute('UPDATE program_renewals SET draft_id=? WHERE id=?', (sent, operation))
            except PlatformError as problem:
                note = str(problem)
        return {'applied': True, 'impact': impact, 'message': sent, 'message_note': note}

    def history(self, bid, limit=8):
        with self.store.repo.read() as db:
            rows = [dict(r) for r in db.execute('''SELECT r.*,t.body AS terms,p.body AS previous FROM program_renewals r
                LEFT JOIN loyalty_terms t ON t.id=r.terms_id LEFT JOIN loyalty_terms p ON p.id=r.previous_terms_id
                WHERE r.business_id=? ORDER BY r.created_at DESC LIMIT ?''', (bid, limit))]
        for row in rows:
            row['terms'] = json.loads(row['terms']) if row['terms'] else {}
            row['previous'] = json.loads(row['previous']) if row['previous'] else {}
        return rows

    def wallet_status(self, bid):
        """Tarjetas con la actualización de Google Wallet todavía pendiente o fallida."""
        with self.store.repo.read() as db:
            rows = db.execute('''SELECT COUNT(*) AS n,COALESCE(SUM(wallet_error IS NOT NULL),0) AS failing
                FROM cards WHERE business_id=? AND test_batch IS NULL AND object_id IS NOT NULL
                AND wallet_state!='ready' ''', (bid,)).fetchone()
        return {'pending': rows['n'], 'failing': rows['failing']}
