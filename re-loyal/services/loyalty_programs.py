"""Condiciones inmutables, derechos ganados y calendario. Sin transporte Wallet."""
import calendar
import hashlib
import json
from datetime import datetime, timezone
from uuid import uuid4
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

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

    def fingerprint(self, db, bid):
        rows=[tuple(r) for r in db.execute('SELECT id,version,cycle,stamps,goal,redeemed FROM cards WHERE business_id=? ORDER BY id',(bid,))]
        p=db.execute('SELECT revision,draft,published FROM programs WHERE business_id=?',(bid,)).fetchone()
        return hashlib.sha256(json.dumps([rows,tuple(p)]).encode()).hexdigest()

    def publish(self, db, bid, program, *, policy='finish', actor=None, operation=None, reason='Publicación'):
        """Delegado: la publicación atómica vive en PlatformService._publish."""
        return self.store._publish(db, bid, program, policy=policy, actor=actor,
                                   operation=operation, reason=reason)

    def transition(self, bid, actor, policy, reason, expected, operation):
        reason=text(reason,'Motivo',200)
        with self.store.repo.transaction() as db:
            self.store.authorize_operator(db,bid,actor)
            if db.execute('SELECT 1 FROM loyalty_transitions WHERE id=? AND business_id=?',(operation,bid)).fetchone():
                return
            if self.fingerprint(db,bid)!=expected:
                raise PlatformError('El programa o sus tarjetas cambiaron. Revisa el impacto de nuevo.')
            row=db.execute('SELECT draft FROM programs WHERE business_id=?',(bid,)).fetchone()
            from domain.program import validate_program
            self.store._publish(db,bid,validate_program(json.loads(row['draft'])),policy=policy,actor=actor,operation=operation,reason=reason)

    def impacts(self, bid, policy):
        # Una sola instantánea: el token siempre corresponde a lo mostrado al operador.
        with self.store.repo.read() as db:
            program = db.execute('SELECT draft FROM programs WHERE business_id=?', (bid,)).fetchone()
            if not program:
                raise PlatformError('Programa no disponible.')
            current = json.loads(program['draft'])
            cards = [dict(row) for row in db.execute(
                'SELECT * FROM cards WHERE business_id=? ORDER BY created_at DESC', (bid,)).fetchall()]
            rows = []
            for card in cards:
                protected = card['stamps'] >= card['goal'] and not card['redeemed']
                value = (card['stamps'] + card['credit']
                         if policy == 'carry' and not protected and not card['redeemed']
                         else (card['credit'] if policy == 'carry' else 0))
                rows.append(dict(id=card['id'], name=card['name'], old=card['stamps'], old_goal=card['goal'],
                    new=card['stamps'] if policy == 'finish' and card['stamps'] else min(value, current['goal']),
                    new_goal=card['goal'] if policy == 'finish' and (card['stamps'] or card['redeemed']) else current['goal'],
                    credit=max(0, value-current['goal']), protected=protected))
            return rows, self.fingerprint(db, bid)

    def restart_card(self, bid, cid, actor, reason, version, operation):
        reason=text(reason,'Motivo',200)
        with self.store.repo.transaction() as db:
            self.store.authorize_operator(db,bid,actor)
            if db.execute('SELECT 1 FROM loyalty_transitions WHERE id=? AND business_id=?',(operation,bid)).fetchone():
                return False
            card=self.store._card(db,bid,cid)
            if str(card['version'])!=str(version):raise PlatformError('La tarjeta cambió. Revisa el reinicio de nuevo.')
            self.archive(db,card,reason,actor,operation)
            program=db.execute('SELECT published,terms_id FROM programs WHERE business_id=?',(bid,)).fetchone()
            goal=json.loads(program['published'])['goal']
            db.execute('''UPDATE cards SET cycle=cycle+1,stamps=0,credit=0,redeemed=0,goal=?,terms_id=?,
                version=version+1,wallet_state=?,next_attempt=0 WHERE id=?''',
                (goal,program['terms_id'],'pending' if self.store.config.mode=='real' else 'disabled',cid))
            db.execute('INSERT INTO loyalty_transitions VALUES(?,?,?,?,?,?,?)',(operation,bid,actor,'reset',reason,1,stamp()))
            self.store.queue_card(db,bid,cid)
            return True

    def schedule(self, bid, actor, data):
        self.store.business(bid)
        try:
            zone=ZoneInfo(data.get('timezone','UTC'))
            start=datetime.fromisoformat(data['start_at']);end=datetime.fromisoformat(data['end_at'])
            if start.tzinfo is None:start=start.replace(tzinfo=zone)
            if end.tzinfo is None:end=end.replace(tzinfo=zone)
            start=start.astimezone(timezone.utc);end=end.astimezone(timezone.utc)
            if end<=start:raise ValueError()
        except (ValueError,KeyError,ZoneInfoNotFoundError):
            raise PlatformError('Revisa las fechas y la zona horaria.') from None
        recurrence = data.get('recurrence', 'none')
        policy = data.get('policy', 'finish')
        if recurrence not in ('none', 'monthly'):
            raise PlatformError('Calendario inválido.')
        if policy != 'finish':
            raise PlatformError('Las promociones automáticas conservan los ciclos en curso. Trasladar o reiniciar requiere una revisión manual del impacto vigente.')
        if recurrence=='monthly' and end>self.month(start,1,zone):
            raise PlatformError('Una promoción mensual no puede solaparse con su siguiente período.')
        program=self.store.program(bid,published=True)
        from domain.program import validate_program
        program=validate_program(dict(program,reward=data.get('reward',''),goal=data.get('goal',0),conditions=data.get('conditions','')))
        with self.store.repo.transaction() as db:
            self.store.authorize_operator(db,bid,actor)
            for row in db.execute("SELECT * FROM loyalty_promotions WHERE business_id=? AND state NOT IN ('ended','cancelled')",(bid,)):
                if recurrence=='monthly' or row['recurrence']=='monthly' or (row['start_at']<end.isoformat() and row['end_at']>start.isoformat()):
                    raise PlatformError('Hay una promoción que se solapa. Finalízala o ajusta las fechas.')
            pid=uid()
            db.execute('INSERT INTO loyalty_promotions VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                (pid,bid,text(data.get('name'),'Nombre',80),json.dumps(program),start.isoformat(),end.isoformat(),str(zone),
                 recurrence,policy,'scheduled',-1,None,actor,stamp()))
        return pid

    @staticmethod
    def month(anchor, count, zone):
        local=anchor.astimezone(zone);m=local.month-1+count;y=local.year+m//12;m=m%12+1
        return local.replace(year=y,month=m,day=min(local.day,calendar.monthrange(y,m)[1])).astimezone(timezone.utc)

    def promotions(self, bid):
        with self.store.repo.read() as db:return [dict(r) for r in db.execute('SELECT * FROM loyalty_promotions WHERE business_id=? ORDER BY start_at DESC',(bid,))]

    def finish(self,bid,pid,actor):
        with self.store.repo.transaction() as db:
            self.store.authorize_operator(db,bid,actor)
            row=db.execute('SELECT * FROM loyalty_promotions WHERE id=? AND business_id=?',(pid,bid)).fetchone()
            if not row:raise PlatformError('Promoción no disponible.')
            self._restore(db,row)
            db.execute("UPDATE loyalty_promotions SET state='cancelled' WHERE id=?",(pid,))

    def _restore(self, db, row):
        p = db.execute('SELECT * FROM programs WHERE business_id=?', (row['business_id'],)).fetchone()
        if p['promotion_id'] == row['id'] and row['base_body']:
            current = json.loads(p['published'])
            # Si el negocio publicó otras condiciones durante la promoción, no las revertimos.
            if economic(current) == economic(json.loads(row['body'])):
                current.update(economic(json.loads(row['base_body'])))
                self.store._publish(db, row['business_id'], current, actor=row['actor_id'], reason='Fin de promoción')
            db.execute('UPDATE programs SET promotion_id=NULL WHERE business_id=?', (row['business_id'],))

    def tick(self, at=None):
        at=at or datetime.now(timezone.utc)
        with self.store.repo.transaction() as db:
            for row in db.execute("SELECT * FROM loyalty_promotions WHERE state IN ('scheduled','active') ORDER BY start_at LIMIT 50").fetchall():
                if row['policy'] != 'finish':
                    # Versiones antiguas pudieron programar transiciones sin revisión vigente.
                    if row['state'] == 'active':
                        self._restore(db, row)
                    db.execute("UPDATE loyalty_promotions SET state='cancelled' WHERE id=?", (row['id'],))
                    continue
                start=datetime.fromisoformat(row['start_at']);end=datetime.fromisoformat(row['end_at']);index=0
                if row['recurrence']=='monthly':
                    zone=ZoneInfo(row['timezone']);local=at.astimezone(zone);anchor=start.astimezone(zone)
                    index=max(0,(local.year-anchor.year)*12+local.month-anchor.month)
                    if self.month(start,index,zone)>at:index=max(0,index-1)
                    start=self.month(datetime.fromisoformat(row['start_at']),index,zone)
                    end=self.month(datetime.fromisoformat(row['end_at']),index,zone)
                if row['state'] == 'active' and index != row['period']:
                    # Cierra la ocurrencia anterior aunque el worker no despertara en su límite.
                    self._restore(db, row)
                if start<=at<end and index!=row['period']:
                    p=db.execute('SELECT * FROM programs WHERE business_id=?',(row['business_id'],)).fetchone()
                    if not db.execute('SELECT 1 FROM businesses WHERE id=? AND active=1',(row['business_id'],)).fetchone():continue
                    current=json.loads(p['published']);current.update(economic(json.loads(row['body'])))
                    self.store._publish(db,row['business_id'],current,policy=row['policy'],actor=row['actor_id'],operation=row['id']+':'+str(index),reason=row['name'])
                    db.execute('UPDATE programs SET promotion_id=? WHERE business_id=?',(row['id'],row['business_id']))
                    db.execute("UPDATE loyalty_promotions SET period=?,state='active',base_body=? WHERE id=?",(index,p['published'],row['id']))
                elif at>=end and row['state']=='active':
                    self._restore(db,row)
                    db.execute('UPDATE loyalty_promotions SET state=? WHERE id=?',('scheduled' if row['recurrence']=='monthly' else 'ended',row['id']))
                elif at>=end and row['recurrence']=='none':
                    db.execute("UPDATE loyalty_promotions SET state='ended' WHERE id=?",(row['id'],))
            # Limpieza acotada por hora: caduca avisos vencidos sin reenviar ni borrar historial.
            iso=at.isoformat();bucket=at.strftime('%Y%m%d%H')
            from repositories.jobs import enqueue as enqueue_job
            stale=db.execute('''SELECT DISTINCT business_id FROM (
                SELECT r.business_id FROM wallet_recipients r
                    JOIN wallet_campaigns c ON c.id=r.campaign_id AND c.business_id=r.business_id
                    WHERE c.expires_at IS NOT NULL AND c.expires_at<=? AND r.status IN ('draft','queued')
                UNION SELECT r.business_id FROM push_deliveries d
                    JOIN push_recipients r ON r.id=d.recipient_id
                    JOIN push_campaigns c ON c.id=r.campaign_id
                    WHERE c.expires_at<=? AND d.status IN ('queued','failed'))''',(iso,iso)).fetchall()
            for business in stale:
                enqueue_job(db,'cleanup',business['business_id'],key=f"cleanup:{business['business_id']}:{bucket}")
