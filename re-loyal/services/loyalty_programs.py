"""Condiciones inmutables y derechos ganados de cada ciclo. Sin transporte Wallet."""
import json
from datetime import datetime, timezone
from uuid import uuid4

from domain.program import PlatformError, text


def uid():
    return uuid4().hex


def stamp():
    return datetime.now(timezone.utc).isoformat()


def economic(program):
    return {key:program.get(key,'') for key in ('goal','reward','conditions')}


class LoyaltyPrograms:
    def __init__(self, store):
        self.store = store

    def terms(self, db, card):
        row = db.execute('SELECT body FROM loyalty_terms WHERE id=? AND business_id=?',
                         (card.get('terms_id'),card['business_id'])).fetchone()
        if row:
            return dict(json.loads(row['body']),goal=card['goal'])
        row = db.execute('SELECT published,draft FROM programs WHERE business_id=?',(card['business_id'],)).fetchone()
        return dict(json.loads(row['published'] or row['draft']),goal=card['goal'])

    def card_program(self, db, bid, card):
        """Diseño vigente con las condiciones económicas exactas del ciclo."""
        row = db.execute('SELECT published,draft FROM programs WHERE business_id=?', (bid,)).fetchone()
        if not row or not (row['published'] or row['draft']):
            raise PlatformError('Programa no disponible.')
        program = json.loads(row['published'] or row['draft'])
        program.update(economic(self.terms(db, card)))
        program['goal'] = card['goal']
        return program

    def reward(self, db, card):
        if card['stamps'] < card['goal']:
            return
        db.execute('''INSERT INTO earned_rewards(id,business_id,card_id,cycle,terms,status,earned_at,redeemed_at,source)
            VALUES(?,?,?,?,?,?,?,?,?) ON CONFLICT(card_id,cycle) DO NOTHING''',
            (uid(),card['business_id'],card['id'],card['cycle'],json.dumps(self.terms(db,card)),
             'redeemed' if card['redeemed'] else 'pending',stamp(),None,'earned'))

    def archive(self, db, card, reason, actor, operation):
        self.reward(db,card)
        db.execute('''INSERT INTO card_archive VALUES(?,?,?,?,?,?,?,?,?,?) ON CONFLICT(card_id,cycle) DO NOTHING''',
            (uid(),card['business_id'],card['id'],card['cycle'],card['stamps'],json.dumps(self.terms(db,card)),
             reason,actor,stamp(),operation))
