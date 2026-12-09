"""Casos de uso: identidad, tenants, publicación, tarjetas y outbox atómica."""
import hashlib
import hmac
import json
import re
import secrets
import sqlite3
import time
from datetime import datetime, timezone
from uuid import uuid4

from werkzeug.security import check_password_hash, generate_password_hash

from domain.program import (EnrollmentConflict, PlatformError, default_program, email_address,
                            phone, text, validate_program)
from repositories.platform import PlatformRepository
from services.card_art import brand_defaults
from services.notifications import enqueue
from repositories.jobs import enqueue as enqueue_job


def now():
    return datetime.now(timezone.utc).isoformat()


def uid():
    return uuid4().hex


class PlatformService:
    def __init__(self, path, config):
        self.repo = PlatformRepository(path, initialize=config.environment == 'test')
        self.config = config
        self.dummy_hash = generate_password_hash(secrets.token_hex(16))

    def limit(self, key, maximum=10):
        key = hashlib.sha256(key.encode()).hexdigest()
        tick = int(time.time())
        with self.repo.transaction() as db:
            row = db.execute('SELECT * FROM auth_attempts WHERE key=?', (key,)).fetchone()
            count = row['count'] + 1 if row and tick - row['window'] < 900 else 1
            window = row['window'] if row and tick - row['window'] < 900 else tick
            db.execute('INSERT OR REPLACE INTO auth_attempts VALUES(?,?,?)', (key, count, window))
            db.execute('DELETE FROM auth_attempts WHERE window<?', (tick - 86400,))
        if count > maximum:
            raise PlatformError('Demasiados intentos. Espera 15 minutos.')

    @staticmethod
    def account_values(email, password):
        email = (email or '').strip().lower()
        if not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+', email) or len(email) > 254:
            raise PlatformError('Correo inválido.')
        if not isinstance(password, str) or not 12 <= len(password) <= 200:
            raise PlatformError('La contraseña debe tener de 12 a 200 caracteres.')
        return email, generate_password_hash(password)

    def seed(self):
        """Solo CLI explícito. No resetear cuentas ni contraseñas existentes."""
        with self.repo.transaction() as db:
            if db.execute('SELECT 1 FROM users').fetchone():
                raise PlatformError('Ya hay cuentas; no se sobrescribieron.')
            bid = uid()
            db.execute('INSERT INTO businesses(id,name,slug,created_at) VALUES(?,?,?,?)',
                       (bid, 'Gol Dorado', 'gol-dorado', now()))
            p = default_program(logo=self.config.logo)
            db.execute('INSERT INTO programs(business_id,draft) VALUES(?,?)', (bid, json.dumps(p)))
            for email, password, role, tenant in (
                ('admin@reloyal.test', 'Admin-Demo-2026!', 'admin', None),
                ('gol@reloyal.test', 'GolDorado-Demo-2026!', 'business', bid)):
                db.execute('INSERT INTO users(id,email,password_hash,role,business_id) VALUES(?,?,?,?,?)',
                           (uid(), email, generate_password_hash(password), role, tenant))

    def login(self, email, password, peer):
        self.limit('login:' + peer, 20)
        with self.repo.read() as db:
            row = db.execute('SELECT * FROM users WHERE email=?', ((email or '').strip().lower(),)).fetchone()
        valid = check_password_hash(row['password_hash'] if row else self.dummy_hash, password or '')
        if not row or not valid or row['disabled']:
            raise PlatformError('Correo o contraseña incorrectos.')
        return dict(row)

    def user(self, identifier, auth_tag=None):
        with self.repo.read() as db:
            row = db.execute('SELECT * FROM users WHERE id=?', (identifier,)).fetchone()
            if row and (not auth_tag or not hmac.compare_digest(
                    hashlib.sha256(row['password_hash'].encode()).hexdigest(), auth_tag)):
                return None
            if row and row['disabled']:
                return None
            if row and row['business_id']:
                if not db.execute('SELECT 1 FROM businesses WHERE id=? AND active=1',
                                  (row['business_id'],)).fetchone():
                    return None
            return {k: row[k] for k in ('id', 'email', 'role', 'business_id', 'access')} if row else None

    def staff(self, bid):
        with self.repo.read() as db:
            return [dict(r) for r in db.execute('''SELECT id,email,disabled,
                (SELECT MAX(created_at) FROM movements WHERE actor_id=users.id) AS last_activity
                FROM users WHERE business_id=? AND access='staff' ORDER BY email''', (bid,))]

    def add_staff(self, bid, email, password):
        email, hashed = self.account_values(email, password)
        try:
            with self.repo.transaction() as db:
                if db.execute("SELECT COUNT(*) FROM users WHERE business_id=? AND access='staff'", (bid,)).fetchone()[0] >= 20:
                    raise PlatformError('Máximo 20 empleados por local.')
                db.execute("INSERT INTO users(id,email,password_hash,role,business_id,access) VALUES(?,?,?,'business',?,'staff')",
                           (uid(), email, hashed, bid))
        except sqlite3.IntegrityError:
            raise PlatformError('Ese correo ya está en uso.') from None

    def set_staff_active(self, bid, user_id, active):
        """Desactivar conserva la cuenta y su historial; bloquea el acceso de inmediato."""
        with self.repo.transaction() as db:
            changed = db.execute("UPDATE users SET disabled=? WHERE id=? AND business_id=? AND access='staff'",
                                 (0 if active else 1, user_id, bid)).rowcount
        if not changed:
            raise PlatformError('Empleado no encontrado.')

    def reset_staff_password(self, bid, user_id, password):
        _, hashed = self.account_values('x@x.xx', password)
        with self.repo.transaction() as db:
            changed = db.execute("UPDATE users SET password_hash=? WHERE id=? AND business_id=? AND access='staff'",
                                 (hashed, user_id, bid)).rowcount
        if not changed:
            raise PlatformError('Empleado no encontrado.')

    def activity(self, bid=None, limit=60):
        """Movimientos recientes; con bid=None, de todos los locales (administración)."""
        with self.repo.read() as db:
            return [dict(r) for r in db.execute('''SELECT m.id,m.kind,m.quantity,m.cycle,m.test,m.created_at,m.card_id,
                c.name AS customer,u.email AS actor,b.name AS business
                FROM movements m JOIN cards c ON c.business_id=m.business_id AND c.id=m.card_id
                JOIN users u ON u.id=m.actor_id JOIN businesses b ON b.id=m.business_id
                WHERE (? IS NULL OR m.business_id=?) ORDER BY m.created_at DESC LIMIT ?''', (bid, bid, limit))]

    def businesses(self):
        with self.repo.read() as db:
            rows = [dict(r) for r in db.execute('''SELECT b.*, u.email,p.draft,p.published,
                (SELECT COUNT(*) FROM cards WHERE business_id=b.id) AS customers,
                (SELECT COALESCE(SUM(quantity),0) FROM movements WHERE business_id=b.id AND kind='stamp') AS stamps,
                ((SELECT COUNT(*) FROM movements WHERE business_id=b.id AND kind='redeem') +
                 (SELECT COUNT(*) FROM cards WHERE business_id=b.id AND stamps>=goal AND redeemed=0)) AS rewards
                FROM businesses b LEFT JOIN users u ON u.business_id=b.id AND u.access='owner'
                LEFT JOIN programs p ON p.business_id=b.id ORDER BY b.created_at''')]
            for row in rows:
                row['logo'] = json.loads(row.pop('published') or row.pop('draft'))['logo']
                row.pop('draft', None)
            return rows

    def create_business(self, name, slug, email, password):
        name = text(name, 'Nombre', 80)
        if not re.fullmatch(r'[a-z0-9]+(?:-[a-z0-9]+)*', slug or '') or len(slug) > 60:
            raise PlatformError('URL: usa minúsculas, números y guiones, máximo 60 caracteres.')
        email, hashed = self.account_values(email, password)
        try:
            with self.repo.transaction() as db:
                bid = uid()
                db.execute('INSERT INTO businesses(id,name,slug,created_at) VALUES(?,?,?,?)',
                           (bid, name, slug, now()))
                db.execute('INSERT INTO users(id,email,password_hash,role,business_id) VALUES(?,?,?,?,?)',
                           (uid(), email, hashed, 'business', bid))
                program = default_program(name)
                uploads = self.repo.path.parent / 'uploads'
                uploads.mkdir(parents=True, exist_ok=True)
                for key, image in brand_defaults(name).items():
                    filename = uid() + '.png'
                    (uploads / filename).write_bytes(image)
                    db.execute('INSERT INTO media VALUES(?,?)', (filename, bid))
                    program[key] = '/media/' + filename
                db.execute('INSERT INTO programs(business_id,draft) VALUES(?,?)',
                           (bid, json.dumps(program)))
        except sqlite3.IntegrityError:
            raise PlatformError('El correo o la URL ya existen.') from None
        return bid

    def edit_business(self, bid, name, active, email, password=''):
        name = text(name, 'Nombre', 80)
        email, hashed = self.account_values(email, password or secrets.token_hex(16))
        try:
            with self.repo.transaction() as db:
                db.execute('UPDATE businesses SET name=?,active=? WHERE id=?', (name, int(active), bid))
                db.execute("UPDATE users SET email=? WHERE business_id=? AND access='owner'", (email, bid))
                if password:
                    db.execute("UPDATE users SET password_hash=? WHERE business_id=? AND access='owner'", (hashed, bid))
        except sqlite3.IntegrityError:
            raise PlatformError('Correo ya utilizado.') from None

    def business(self, bid=None, slug=None):
        with self.repo.read() as db:
            row = db.execute('SELECT * FROM businesses WHERE ' + ('id=?' if bid else 'slug=?'),
                             (bid or slug,)).fetchone()
            if not row or not row['active']:
                raise PlatformError('Negocio no disponible.')
            return dict(row)

    def program(self, bid, published=False):
        with self.repo.read() as db:
            row = db.execute('SELECT * FROM programs WHERE business_id=?', (bid,)).fetchone()
            if not row or (published and not row['published']):
                raise PlatformError('Programa aún no publicado.')
            return json.loads(row['published' if published else 'draft'])

    def loyalty(self):
        from services.loyalty_programs import LoyaltyPrograms
        return LoyaltyPrograms(self)

    def save_program(self, bid, data):
        previous = self.program(bid)
        data = dict(data)
        for key in ('empty', 'stamp', 'final', 'reward_image', 'hero'):
            data.setdefault(key, previous.get(key, ''))
        data.setdefault('front_layout', previous.get('front_layout','balance_first'))
        p = validate_program(data)
        with self.repo.transaction() as db:
            for key in ('logo', 'hero', 'empty', 'stamp', 'final', 'reward_image'):
                if p[key].startswith('/media/') and not db.execute(
                        'SELECT 1 FROM media WHERE filename=? AND business_id=?', (p[key][7:], bid)).fetchone():
                    raise PlatformError('La imagen no pertenece a tu negocio.')
            db.execute('UPDATE programs SET draft=? WHERE business_id=?', (json.dumps(p), bid))

    def publish(self, bid):
        with self.repo.transaction() as db:
            row = db.execute('SELECT * FROM programs WHERE business_id=?', (bid,)).fetchone()
            p = validate_program(json.loads(row['draft']))
            if row['published'] and json.loads(row['published']) == p and row['terms_id']:
                return
            self._publish(db, bid, p, policy='finish', reason='Publicación')

    def _publish(self, db, bid, program, *, policy='finish', actor=None, operation=None, reason='Publicación'):
        """Publicación atómica con condiciones inmutables y transición revisada."""
        from services.loyalty_programs import LoyaltyPrograms, economic
        if policy not in ('finish', 'carry', 'reset'):
            raise PlatformError('Política de transición inválida.')
        if actor:
            self.authorize_operator(db, bid, actor)
        if policy != 'finish' and not actor:
            raise PlatformError('La transición requiere un operador y revisión explícita.')
        if operation and db.execute('SELECT 1 FROM loyalty_transitions WHERE id=? AND business_id=?',
                                    (operation, bid)).fetchone():
            return False
        previous = db.execute('SELECT * FROM programs WHERE business_id=?', (bid,)).fetchone()
        if not previous:
            raise PlatformError('Programa no disponible.')
        old = json.loads(previous['published']) if previous['published'] else None
        changed = not old or economic(old) != economic(program)
        terms_id = previous['terms_id']
        if changed or not terms_id:
            # Cada cambio económico crea condiciones nuevas; las anteriores no se reescriben.
            terms_id = uid()
            db.execute('INSERT INTO loyalty_terms(id,business_id,body,created_at,source) VALUES(?,?,?,?,?)',
                       (terms_id, bid, json.dumps(program), now(), 'published'))
        loyalty = LoyaltyPrograms(self)
        affected = 0
        for row in db.execute('SELECT * FROM cards WHERE business_id=?', (bid,)).fetchall():
            card = dict(row)
            loyalty.reward(db, card)
            if not changed:
                if card['terms_id'] != terms_id and not card['stamps'] and not card['redeemed']:
                    db.execute('UPDATE cards SET terms_id=?,goal=? WHERE business_id=? AND id=?',
                               (terms_id, program['goal'], bid, card['id']))
                continue
            if not card['stamps'] and not card['redeemed']:
                # Ciclo vacío: puede adoptar las condiciones nuevas sin perder nada.
                db.execute('UPDATE cards SET terms_id=?,goal=? WHERE business_id=? AND id=?',
                           (terms_id, program['goal'], bid, card['id']))
                continue
            if policy == 'finish':
                # El ciclo en curso termina con sus condiciones originales.
                continue
            loyalty.archive(db, card, reason, actor, operation)
            if policy == 'carry' and not card['redeemed'] and card['stamps'] < card['goal']:
                value = card['stamps'] + card['credit']
            else:
                value = card['credit'] if policy == 'carry' else 0
            balance = min(value, program['goal'])
            db.execute('''UPDATE cards SET cycle=cycle+1,terms_id=?,goal=?,stamps=?,credit=?,redeemed=0,
                wallet_state=?,next_attempt=0 WHERE business_id=? AND id=?''',
                       (terms_id, program['goal'], balance, max(0, value - program['goal']),
                        'pending' if self.config.mode == 'real' else 'disabled', bid, card['id']))
            loyalty.reward(db, self._card(db, bid, card['id']))
            affected += 1
        db.execute('UPDATE programs SET published=?,terms_id=?,revision=revision+1,wallet_error=NULL WHERE business_id=?',
                   (json.dumps(program), terms_id, bid))
        db.execute('INSERT INTO program_versions VALUES(?,?,?)', (bid, previous['revision'] + 1, json.dumps(program)))
        db.execute('UPDATE businesses SET name=? WHERE id=?', (program['business'], bid))
        db.execute("UPDATE cards SET version=version+1,wallet_state=?,next_attempt=0 WHERE business_id=?",
                   ('pending' if self.config.mode == 'real' else 'disabled', bid))
        if policy != 'finish' or actor:
            db.execute('''INSERT INTO loyalty_transitions(id,business_id,actor_id,policy,reason,affected,created_at)
                VALUES(?,?,?,?,?,?,?)''', (operation or uid(), bid, actor, policy, reason, affected, now()))
        if self.config.mode == 'real':
            enqueue_job(db, 'program', bid, key=f'program:{bid}:{previous["revision"]+1}')
            for card in db.execute('SELECT id FROM cards WHERE business_id=?', (bid,)).fetchall():
                self.queue_card(db, bid, card['id'])
        return True

    def queue_card(self, db, bid, cid):
        if self.config.mode == 'real':
            version = db.execute('SELECT version FROM cards WHERE business_id=? AND id=?', (bid, cid)).fetchone()[0]
            enqueue_job(db, 'card', bid, cid=cid, key=f'card:{cid}:{version}')

    def event(self, db, bid, cid, kind):
        eid = uid()
        db.execute('INSERT INTO events VALUES(?,?,?,?,?)', (eid, bid, cid, kind, now()))
        enqueue(db, uid(), eid, bid, cid, kind)

    def enroll(self, bid, data, current_id=None):
        name = text(data.get('name', ''), 'Nombre', 80)
        number = phone(data.get('phone', ''))
        email = email_address(data.get('email', ''))
        if data.get('consent') != 'yes':
            raise PlatformError('Acepta las condiciones del programa.')
        with self.repo.transaction() as db:
            row = db.execute('''SELECT p.published,p.terms_id FROM programs p JOIN businesses b ON b.id=p.business_id
                WHERE p.business_id=? AND b.active=1''', (bid,)).fetchone()
            if not row or not row['published']:
                raise PlatformError('Programa no disponible.')
            p = json.loads(row['published'])
            old = db.execute('SELECT id FROM cards WHERE business_id=? AND phone=?', (bid, number)).fetchone()
            if old:
                if old['id'] == current_id:
                    return old['id'], None
                raise EnrollmentConflict('Este número de teléfono ya está registrado en este local. Recupera tu tarjeta con tu código privado; no se creó un duplicado.')
            cid, recovery = uid(), secrets.token_hex(16)
            db.execute('''INSERT INTO cards(id,business_id,name,phone,email,recovery_hash,consent_at,marketing,
                goal,created_at,wallet_state,wallet_consent,terms_id) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)''',
                (cid, bid, name, number, email, hashlib.sha256(recovery.encode()).hexdigest(), now(),
                 int(data.get('marketing') == 'yes'), p['goal'], now(),
                  'pending' if self.config.mode == 'real' else 'disabled', int(data.get('wallet_consent') == 'yes'),
                  row['terms_id']))
            self.event(db, bid, cid, 'welcome')
            self.queue_card(db, bid, cid)
            revision = db.execute('SELECT revision FROM programs WHERE business_id=?', (bid,)).fetchone()[0]
            for kind, accepted in (('terms', True), ('whatsapp', data.get('marketing') == 'yes'),
                                   ('wallet', data.get('wallet_consent') == 'yes'),
                                   ('email', bool(email))):
                db.execute('INSERT INTO consents VALUES(?,?,?,?,?,?,?)',
                           (uid(), bid, cid, kind, int(accepted), str(revision), now()))
        return cid, recovery

    def recover(self, bid, number, code):
        number = phone(number)
        with self.repo.read() as db:
            row = db.execute('SELECT * FROM cards WHERE business_id=? AND phone=?', (bid, number)).fetchone()
            digest = hashlib.sha256((code or '').encode()).hexdigest()
            if not row or not hmac.compare_digest(row['recovery_hash'], digest):
                raise PlatformError('Teléfono o código privado incorrectos.')
            return row['id']

    def card(self, bid, cid):
        with self.repo.read() as db:
            return self._card(db, bid, cid)

    def card_program(self, bid, cid, card=None):
        """Programa de presentación con las condiciones del ciclo del titular."""
        with self.repo.read() as db:
            card = card or self._card(db, bid, cid)
            return self.loyalty().card_program(db, bid, card)

    @staticmethod
    def _card(db, bid, cid):
        row = db.execute('''SELECT c.*,(SELECT COUNT(*) FROM earned_rewards r
            WHERE r.business_id=c.business_id AND r.card_id=c.id AND r.status='pending') AS pending_rewards
            FROM cards c WHERE c.business_id=? AND c.id=?''', (bid, cid)).fetchone()
        if not row:
            raise PlatformError('Tarjeta no disponible. Inscríbete o recupera tu acceso.')
        return dict(row)

    def cards(self, bid, query=''):
        with self.repo.read() as db:
            return [dict(r) for r in db.execute('''SELECT c.*,(SELECT COUNT(*) FROM earned_rewards r
                WHERE r.business_id=c.business_id AND r.card_id=c.id AND r.status='pending') AS pending_rewards
                FROM cards c WHERE c.business_id=?
                AND (instr(lower(c.name),lower(?))>0 OR instr(c.phone,?)>0 OR c.id=?) ORDER BY c.created_at DESC''',
                (bid, query, query, query))]

    def movement(self, bid, cid, kind, actor_id, *, quantity=1, test=False, operation_key=None, reward_cycle=None):
        if kind not in ('stamp', 'redeem'):
            raise PlatformError('Operación inválida.')
        if not re.fullmatch(r'[0-9]{1,2}', str(quantity)) or not 1 <= int(quantity) <= 30:
            raise PlatformError('Introduce entre 1 y 30 sellos.')
        quantity = int(quantity)
        if (test or quantity != 1) and not self.config.test_tools:
            raise PlatformError('Los sellos personalizados requieren iniciar con --loyalty-tests.')
        if quantity != 1 and (not test or kind != 'stamp'):
            raise PlatformError('La cantidad personalizada solo corresponde a sellos de prueba.')
        if reward_cycle not in (None, ''):
            if kind != 'redeem' or not re.fullmatch(r'[0-9]+', str(reward_cycle)) or int(reward_cycle) < 1:
                raise PlatformError('Ciclo de recompensa inválido.')
            reward_cycle = int(reward_cycle)
        else:
            reward_cycle = None
        operation_key = text(operation_key or uid(), 'Operación', 80)
        with self.repo.transaction() as db:
            self.authorize_operator(db, bid, actor_id)
            previous = db.execute('SELECT * FROM movements WHERE business_id=? AND operation_key=?',
                                  (bid, operation_key)).fetchone()
            if previous:
                if ((previous['card_id'], previous['kind'], previous['quantity'], previous['test'])
                        != (cid, kind, quantity, int(test))
                        or (reward_cycle is not None and previous['cycle'] != reward_cycle)):
                    raise PlatformError('La operación ya se utilizó para otros datos.')
                return
            card = self._card(db, bid, cid)
            from services.loyalty_programs import LoyaltyPrograms
            loyalty = LoyaltyPrograms(self)
            target_cycle = card['cycle']
            if kind == 'stamp':
                if card['redeemed']:
                    raise PlatformError('Esta recompensa ya fue entregada. Tarjeta completada.')
                if card['stamps'] >= card['goal']:
                    raise PlatformError('Recompensa conseguida. Registra su entrega.')
                if card['stamps'] + quantity > card['goal']:
                    raise PlatformError(f"Solo faltan {card['goal'] - card['stamps']} sellos. No se excedió la meta.")
            else:
                target_cycle = reward_cycle or card['cycle']
                if target_cycle == card['cycle']:
                    if card['redeemed']:
                        raise PlatformError('Esta recompensa ya fue entregada. Tarjeta completada.')
                    if card['stamps'] < card['goal']:
                        raise PlatformError('Todavía faltan sellos para entregar la recompensa.')
                    # También cubre snapshots antiguos que aún no tenían derecho materializado.
                    loyalty.reward(db, card)
                reward = db.execute('''SELECT id FROM earned_rewards
                    WHERE business_id=? AND card_id=? AND cycle=? AND status='pending' ''',
                    (bid, cid, target_cycle)).fetchone()
                if not reward:
                    raise PlatformError('Esa recompensa no está disponible o ya fue entregada.')
            day = datetime.now().astimezone().date().isoformat()
            if kind == 'stamp' and not test and db.execute('''SELECT 1 FROM movements
                WHERE business_id=? AND card_id=? AND kind='stamp' AND day=? AND test=0''', (bid, cid, day)).fetchone():
                raise PlatformError('Ya recibió un sello hoy. Máximo uno por día, también entre ciclos.')
            try:
                db.execute('INSERT INTO movements VALUES(?,?,?,?,?,?,?,?,?,?,?)',
                           (uid(), bid, cid, kind, day, actor_id, now(),
                            quantity, target_cycle, int(test), operation_key))
            except sqlite3.IntegrityError:
                raise PlatformError('Operación ya registrada hoy. Máximo un sello diario.') from None
            if kind == 'stamp':
                field = f'stamps=stamps+{quantity}'
            else:
                # Un premio anterior no cambia el estado de canje del ciclo actual.
                field = 'redeemed=1' if target_cycle == card['cycle'] else 'redeemed=redeemed'
            db.execute(f'''UPDATE cards SET {field},version=version+1,wallet_state=?,next_attempt=0
                WHERE business_id=? AND id=?''', ('pending' if self.config.mode == 'real' else 'disabled', bid, cid))
            if kind == 'redeem':
                db.execute('''UPDATE earned_rewards SET status='redeemed',redeemed_at=?
                    WHERE business_id=? AND card_id=? AND cycle=? AND status='pending' ''',
                           (now(), bid, cid, target_cycle))
            else:
                loyalty.reward(db, self._card(db, bid, cid))
            self.event(db, bid, cid, kind)
            self.queue_card(db, bid, cid)
            if kind == 'stamp' and card['stamps'] + quantity == card['goal']:
                self.event(db, bid, cid, 'reward_earned')

    def next_test_cycle(self, bid, cid, actor_id, expected_cycle):
        if not self.config.test_tools:
            raise PlatformError('Nuevo ciclo de pruebas no habilitado.')
        return self.next_cycle(bid, cid, actor_id, expected_cycle, test=True)

    def next_cycle(self, bid, cid, actor_id, expected_cycle, *, test=False):
        if test and not self.config.test_tools:
            raise PlatformError('Herramientas de pruebas no habilitadas.')
        with self.repo.transaction() as db:
            self.authorize_operator(db, bid, actor_id)
            card = self._card(db, bid, cid)
            if not card['redeemed'] or str(card['cycle']) != str(expected_cycle):
                raise PlatformError('Primero entrega la recompensa del ciclo actual. No se reinició la tarjeta.')
            from services.loyalty_programs import LoyaltyPrograms
            LoyaltyPrograms(self).archive(db, card, 'cycle', actor_id, None)
            db.execute('INSERT INTO cycle_resets VALUES(?,?,?,?,?,?,?)',
                       (uid(), bid, cid, card['cycle'] + 1, actor_id, now(), int(test)))
            published = db.execute('SELECT published,terms_id FROM programs WHERE business_id=?', (bid,)).fetchone()
            goal = json.loads(published['published'])['goal'] if published and published['published'] else card['goal']
            value, credit = card['credit'] or 0, 0
            if value > goal:
                credit, value = value - goal, goal
            db.execute('''UPDATE cards SET cycle=cycle+1,stamps=?,credit=?,redeemed=0,goal=?,terms_id=?,
                version=version+1,wallet_state=?,next_attempt=0 WHERE business_id=? AND id=?''',
                (value, credit, goal, published['terms_id'] if published else card['terms_id'],
                 'pending' if self.config.mode == 'real' else 'disabled', bid, cid))
            LoyaltyPrograms(self).reward(db, self._card(db, bid, cid))
            self.event(db, bid, cid, 'cycle_started')
            self.queue_card(db, bid, cid)

    @staticmethod
    def authorize_operator(db, bid, actor_id):
        if not db.execute('''SELECT 1 FROM users u JOIN businesses b ON b.id=?
            WHERE u.id=? AND b.active=1 AND (u.role='admin' OR (u.role='business' AND u.business_id=b.id))''',
                          (bid, actor_id)).fetchone():
            raise PlatformError('No tienes permiso para gestionar este local.')

    def delete_customer(self, bid, cid, actor_id):
        """Borrado local completo + baja externa durable sin conservar teléfono/nombre."""
        with self.repo.transaction() as db:
            self.authorize_operator(db, bid, actor_id)
            card = self._card(db, bid, cid)
            if db.execute('''SELECT 1 FROM wallet_recipients WHERE business_id=? AND card_id=?
                AND status='sending' AND lease_until>?''', (bid, cid, int(time.time()))).fetchone():
                raise PlatformError('Hay un mensaje Wallet en curso. Espera a que termine antes de eliminar al cliente.')
            program = db.execute('SELECT class_id FROM programs WHERE business_id=?', (bid,)).fetchone()
            class_id = program['class_id'] if program else None
            object_id = card['object_id']
            if not object_id and self.config.mode == 'real' and class_id:
                object_id = class_id.split('.')[0] + '.card-' + cid
            if object_id and class_id:
                revocation = uid()
                db.execute('''INSERT INTO wallet_revocations(id,business_id,card_id,object_id,class_id,actor_id,created_at)
                    VALUES(?,?,?,?,?,?,?)''', (revocation, bid, cid, object_id, class_id, actor_id, now()))
                enqueue_job(db, 'revoke', bid, cid=cid, key=f'revoke:{revocation}', payload={'revocation': revocation})
            db.execute("UPDATE wallet_jobs SET status='cancelled',lease_until=0 WHERE business_id=? AND card_id=? AND kind IN ('card','message') AND status IN ('queued','running')", (bid, cid))
            db.execute('''DELETE FROM notification_attempts WHERE notification_id IN
                (SELECT n.id FROM notifications n JOIN events e ON e.id=n.event_id WHERE e.business_id=? AND e.card_id=?)''', (bid, cid))
            db.execute('DELETE FROM notifications WHERE event_id IN (SELECT id FROM events WHERE business_id=? AND card_id=?)', (bid, cid))
            db.execute('''DELETE FROM push_deliveries WHERE recipient_id IN
                (SELECT id FROM push_recipients WHERE business_id=? AND card_id=?)''', (bid, cid))
            for table in ('push_recipients', 'push_subscriptions', 'earned_rewards', 'card_archive',
                          'customer_audit', 'wallet_recipients', 'consents', 'events', 'cycle_resets', 'movements'):
                db.execute(f'DELETE FROM {table} WHERE business_id=? AND card_id=?', (bid, cid))
            db.execute('''DELETE FROM push_campaigns WHERE business_id=? AND NOT EXISTS
                (SELECT 1 FROM push_recipients WHERE campaign_id=push_campaigns.id)''', (bid,))
            db.execute('''DELETE FROM wallet_campaigns WHERE business_id=? AND NOT EXISTS
                (SELECT 1 FROM wallet_recipients WHERE campaign_id=wallet_campaigns.id)''', (bid,))
            db.execute('DELETE FROM cards WHERE business_id=? AND id=?', (bid, cid))
            return bool(object_id and class_id)

    def revocations(self, bid):
        with self.repo.read() as db:
            return [dict(r) for r in db.execute('SELECT * FROM wallet_revocations WHERE business_id=? ORDER BY created_at DESC', (bid,))]

    def totals(self, bid):
        with self.repo.read() as db:
            return {'stamps': db.execute("SELECT COALESCE(SUM(quantity),0) FROM movements WHERE business_id=? AND kind='stamp'", (bid,)).fetchone()[0],
                    'rewards': db.execute("SELECT COUNT(*) FROM movements WHERE business_id=? AND kind='redeem'", (bid,)).fetchone()[0]
                    + db.execute("SELECT COUNT(*) FROM earned_rewards WHERE business_id=? AND status='pending'", (bid,)).fetchone()[0]}

    def update_customer(self, bid, cid, data):
        name = text(data.get('name', ''), 'Nombre', 80)
        number = phone(data.get('phone', ''))
        email = email_address(data.get('email', ''))
        try:
            with self.repo.transaction() as db:
                card = self._card(db, bid, cid)
                digest = hashlib.sha256(data.get('recovery_code', '').encode()).hexdigest()
                if number != card['phone'] and not hmac.compare_digest(digest, card['recovery_hash']):
                    raise PlatformError('Para cambiar teléfono necesitas tu código privado de recuperación.')
                db.execute('''UPDATE cards SET name=?,phone=?,email=?,marketing=?,version=version+1,
                    wallet_state=?,next_attempt=0 WHERE business_id=? AND id=?''',
                    (name, number, email, int(data.get('marketing') == 'yes'),
                       'pending' if self.config.mode == 'real' else 'disabled', bid, cid))
                self.queue_card(db, bid, cid)
                changed = {key: value for key, value in
                           (('name', name), ('phone', number), ('email', email))
                           if str(card[key] or '') != value}
                if changed:
                    db.execute('''INSERT INTO customer_audit(id,business_id,card_id,actor_id,kind,detail,created_at)
                        VALUES(?,?,?,?,?,?,?)''',
                        (uid(), bid, cid, data.get('actor_id') or '', 'profile',
                         json.dumps({'fields': sorted(changed)}), now()))
                if bool(card['marketing']) != (data.get('marketing') == 'yes'):
                    db.execute('INSERT INTO consents VALUES(?,?,?,?,?,?,?)',
                                (uid(), bid, cid, 'whatsapp', int(data.get('marketing') == 'yes'), 'preferences-v1', now()))
                if bool(card['email']) != bool(email):
                    db.execute('INSERT INTO consents VALUES(?,?,?,?,?,?,?)',
                                (uid(), bid, cid, 'email', int(bool(email)), 'preferences-v1', now()))
                # wallet_consent se conserva como dato histórico; no autoriza ni bloquea
                # mensajes Google. hasUsers determina su disponibilidad.
                if data.get('marketing') != 'yes':
                    db.execute('''UPDATE notifications SET status='blocked_consent' WHERE event_id IN
                        (SELECT id FROM events WHERE business_id=? AND card_id=?) AND status!='sent' ''', (bid, cid))
        except sqlite3.IntegrityError:
            raise PlatformError('Ese teléfono ya pertenece al programa.') from None

    def history(self, bid, cid):
        with self.repo.read() as db:
            return [dict(r) for r in db.execute('''SELECT * FROM movements WHERE business_id=? AND card_id=?
                ORDER BY created_at DESC''', (bid, cid))]

    def earned_rewards(self, bid, cid):
        with self.repo.read() as db:
            rewards = []
            for row in db.execute('''SELECT * FROM earned_rewards WHERE business_id=? AND card_id=?
                ORDER BY cycle DESC''', (bid, cid)):
                reward = dict(row)
                reward['reward_label'] = json.loads(reward['terms']).get('reward', 'Recompensa')
                rewards.append(reward)
            return rewards

    def customer_audit(self, bid, cid):
        with self.repo.read() as db:
            return [dict(r) for r in db.execute('''SELECT * FROM customer_audit WHERE business_id=? AND card_id=?
                ORDER BY created_at DESC''', (bid, cid))]

    def communications(self, bid, enabled):
        with self.repo.transaction() as db:
            db.execute('UPDATE businesses SET communications=? WHERE id=?', (int(enabled), bid))
            if not enabled:
                db.execute('''UPDATE notifications SET status='blocked_consent' WHERE event_id IN
                    (SELECT id FROM events WHERE business_id=?) AND status!='sent' ''', (bid,))

    def cycle_starts(self, bid, cid):
        with self.repo.read() as db:
            return [dict(r) for r in db.execute('SELECT * FROM cycle_resets WHERE business_id=? AND card_id=? ORDER BY cycle DESC', (bid, cid))]

    def notifications(self, bid):
        with self.repo.read() as db:
            return [dict(r) for r in db.execute('''SELECT n.*,e.kind,e.created_at FROM notifications n
                JOIN events e ON e.id=n.event_id WHERE e.business_id=? ORDER BY e.created_at DESC LIMIT 100''', (bid,))]
