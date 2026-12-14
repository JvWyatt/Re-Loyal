"""Casos de uso: identidad, tenants, publicación, tarjetas y outbox atómica."""
import hashlib
import hmac
import json
import re
import secrets
import sqlite3
import time
from datetime import date, datetime, timezone
from uuid import uuid4

from werkzeug.security import check_password_hash, generate_password_hash

from domain.program import (EnrollmentConflict, PlatformError, birth_date as clean_birth, default_program,
                            email_address, phone, program_expired, text, validate_program)
from repositories.platform import PlatformRepository
from services.card_art import brand_defaults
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
        """Ventana de uso: cada llamada consume cuota (perfil, Wallet, publicaciones)."""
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

    def check_limit(self, key, maximum=10):
        """Comprueba el bloqueo sin consumir cuota: solo los fallos cuentan.

        Un uso legítimo (acierto) no debe agotar la cuota de una IP compartida.
        """
        key = hashlib.sha256(key.encode()).hexdigest()
        tick = int(time.time())
        with self.repo.read() as db:
            row = db.execute('SELECT count,window FROM auth_attempts WHERE key=?', (key,)).fetchone()
        if row and tick - row['window'] < 900 and row['count'] >= maximum:
            raise PlatformError('Demasiados intentos. Espera 15 minutos.')

    def fail(self, key):
        """Suma un fallo a la ventana de 15 minutos."""
        key = hashlib.sha256(key.encode()).hexdigest()
        tick = int(time.time())
        with self.repo.transaction() as db:
            row = db.execute('SELECT * FROM auth_attempts WHERE key=?', (key,)).fetchone()
            count = row['count'] + 1 if row and tick - row['window'] < 900 else 1
            window = row['window'] if row and tick - row['window'] < 900 else tick
            db.execute('INSERT OR REPLACE INTO auth_attempts VALUES(?,?,?)', (key, count, window))
            db.execute('DELETE FROM auth_attempts WHERE window<?', (tick - 86400,))

    def clear_limit(self, key):
        """Un acierto borra el contador: el uso legítimo no se bloquea a sí mismo."""
        key = hashlib.sha256(key.encode()).hexdigest()
        with self.repo.transaction() as db:
            db.execute('DELETE FROM auth_attempts WHERE key=?', (key,))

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

    def create_admin(self, email, password):
        """Primer administrador de un servidor nuevo (sin cuentas de demostración)."""
        email, hashed = self.account_values(email, password)
        try:
            with self.repo.transaction() as db:
                db.execute("INSERT INTO users(id,email,password_hash,role,business_id) VALUES(?,?,?,'admin',NULL)",
                           (uid(), email, hashed))
        except sqlite3.IntegrityError:
            raise PlatformError('Ese correo ya está en uso.') from None

    def login(self, email, password, peer):
        account = (email or '').strip().lower()
        peer_key = 'login:' + peer
        account_key = 'login-account:' + account
        # Solo los fallos consumen cuota: entrar bien no agota el margen de la IP ni el de la cuenta.
        self.check_limit(peer_key, 20)
        self.check_limit(account_key, 10)
        with self.repo.read() as db:
            row = db.execute('SELECT * FROM users WHERE email=?', (account,)).fetchone()
        valid = check_password_hash(row['password_hash'] if row else self.dummy_hash, password or '')
        if not row or not valid or row['disabled'] or row['access'] != 'owner':
            self.fail(peer_key)
            self.fail(account_key)
            raise PlatformError('Correo o contraseña incorrectos.')
        self.clear_limit(peer_key)
        self.clear_limit(account_key)
        return dict(row)

    def user(self, identifier, auth_tag=None):
        with self.repo.read() as db:
            row = db.execute('SELECT * FROM users WHERE id=?', (identifier,)).fetchone()
            if row and (not auth_tag or not hmac.compare_digest(
                    hashlib.sha256(row['password_hash'].encode()).hexdigest(), auth_tag)):
                return None
            if row and (row['disabled'] or row['access'] != 'owner'):
                return None
            if row and row['business_id']:
                if not db.execute('SELECT 1 FROM businesses WHERE id=? AND active=1',
                                  (row['business_id'],)).fetchone():
                    return None
            return {k: row[k] for k in ('id', 'email', 'role', 'business_id', 'access')} if row else None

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
        for key in ('empty', 'stamp', 'final', 'reward_image'):
            data.setdefault(key, previous.get(key, ''))
        p = validate_program(data)
        with self.repo.transaction() as db:
            for key in ('logo', 'empty', 'stamp', 'final', 'reward_image', 'stamp_icon', 'final_icon'):
                if p[key].startswith('/media/') and not db.execute(
                        'SELECT 1 FROM media WHERE filename=? AND business_id=?', (p[key][7:], bid)).fetchone():
                    raise PlatformError('La imagen no pertenece a tu negocio.')
            db.execute('UPDATE programs SET draft=? WHERE business_id=?', (json.dumps(p), bid))

    def publish(self, bid):
        with self.repo.transaction() as db:
            row = db.execute('SELECT * FROM programs WHERE business_id=?', (bid,)).fetchone()
            p = validate_program(json.loads(row['draft']), strict=False)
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
        # Una renovación (policy != finish) siempre abre condiciones nuevas, aunque premio y meta coincidan.
        changed = policy != 'finish' or not old or economic(old) != economic(program)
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
        # Los datos de prueba nunca se sincronizan con Google ni generan trabajos reales.
        if db.execute('SELECT 1 FROM cards WHERE business_id=? AND id=? AND test_batch IS NOT NULL', (bid, cid)).fetchone():
            return
        if self.config.mode == 'real':
            version = db.execute('SELECT version FROM cards WHERE business_id=? AND id=?', (bid, cid)).fetchone()[0]
            enqueue_job(db, 'card', bid, cid=cid, key=f'card:{cid}:{version}')

    def event(self, db, bid, cid, kind):
        eid = uid()
        db.execute('INSERT INTO events VALUES(?,?,?,?,?)', (eid, bid, cid, kind, now()))

    def enroll(self, bid, data, current_id=None, *, test_batch=None):
        name = text(data.get('name', ''), 'Nombre', 80)
        number = phone(data.get('phone', ''))
        email = email_address(data.get('email', ''))
        birth = clean_birth(data.get('birth_date', ''))
        if data.get('consent') != 'yes':
            raise PlatformError('Acepta las condiciones del programa.')
        with self.repo.transaction() as db:
            row = db.execute('''SELECT p.published,p.terms_id FROM programs p JOIN businesses b ON b.id=p.business_id
                WHERE p.business_id=? AND b.active=1''', (bid,)).fetchone()
            if not row or not row['published']:
                raise PlatformError('Programa no disponible.')
            p = json.loads(row['published'])
            if program_expired(p) and not test_batch:
                raise PlatformError('Este programa ya terminó. Pregunta en el negocio por el siguiente.')
            old = db.execute('SELECT id FROM cards WHERE business_id=? AND phone=?', (bid, number)).fetchone()
            if old:
                if old['id'] == current_id:
                    return old['id'], None
                raise EnrollmentConflict('Este número ya está registrado. Recupera tu tarjeta con tu teléfono y fecha de nacimiento; no se creó un duplicado.')
            # El identificador del QR es aleatorio y opaco: no contiene ningún dato personal.
            cid, recovery = uid(), secrets.token_hex(16)
            db.execute('''INSERT INTO cards(id,business_id,name,phone,email,birth_date,recovery_hash,consent_at,marketing,
                goal,created_at,wallet_state,wallet_consent,terms_id,test_batch) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)''',
                (cid, bid, name, number, email, birth, hashlib.sha256(recovery.encode()).hexdigest(), now(),
                 0, p['goal'], now(),
                 'disabled' if test_batch else ('pending' if self.config.mode == 'real' else 'disabled'),
                 0, row['terms_id'], test_batch))
            self.event(db, bid, cid, 'welcome')
            self.queue_card(db, bid, cid)
            revision = db.execute('SELECT revision FROM programs WHERE business_id=?', (bid,)).fetchone()[0]
            db.execute('INSERT INTO consents VALUES(?,?,?,?,?,?,?)',
                       (uid(), bid, cid, 'terms', 1, str(revision), now()))
        return cid, recovery

    def recover(self, bid, number, birth='', code=''):
        """Recupera la tarjeta con teléfono + fecha de nacimiento (o el código privado antiguo).

        La respuesta de error es la misma en todos los casos y los intentos fallidos se limitan
        en la ruta web. No se revela si el teléfono existe.
        """
        number = phone(number)
        with self.repo.read() as db:
            row = db.execute('SELECT * FROM cards WHERE business_id=? AND phone=?', (bid, number)).fetchone()
        ok = False
        if row:
            if (code or '').strip():
                digest = hashlib.sha256(code.strip().encode()).hexdigest()
                ok = hmac.compare_digest(row['recovery_hash'], digest)
            elif row['birth_date'] and (birth or '').strip():
                ok = hmac.compare_digest(row['birth_date'].encode(), (birth or '').strip().encode())
        if not ok:
            raise PlatformError('Teléfono o fecha de nacimiento incorrectos.')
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

    @staticmethod
    def _cards(db, bid, ids, *, strict=True):
        """Tarjetas propias del local en una consulta por bloque, no una por cliente."""
        wanted = list(dict.fromkeys(ids))
        found = {}
        for start in range(0, len(wanted), 400):
            chunk = wanted[start:start + 400]
            placeholders = ','.join('?' * len(chunk))
            for row in db.execute(f'''SELECT c.*,(SELECT COUNT(*) FROM earned_rewards r
                WHERE r.business_id=c.business_id AND r.card_id=c.id AND r.status='pending') AS pending_rewards
                FROM cards c WHERE c.business_id=? AND c.id IN ({placeholders})''', [bid, *chunk]):
                found[row['id']] = dict(row)
        if strict and len(found) != len(wanted):
            raise PlatformError('Alguno de los clientes seleccionados ya no está disponible.')
        return [found[cid] for cid in wanted if cid in found]

    def cards_by_ids(self, bid, ids, *, strict=True):
        with self.repo.read() as db:
            return self._cards(db, bid, ids, strict=strict)

    def movement(self, bid, cid, kind, actor_id, *, operation_key=None, reward_cycle=None):
        """Un sello (o la entrega de una recompensa). Idempotente por `operation_key`.

        Protecciones: un sello por cliente y día, nunca por encima de la meta y la misma
        pulsación repetida (doble toque, recarga) no se registra dos veces. Al entregar la
        recompensa del ciclo actual, el ciclo siguiente empieza solo.
        """
        if kind not in ('stamp', 'redeem'):
            raise PlatformError('Operación inválida.')
        if reward_cycle not in (None, ''):
            if kind != 'redeem' or not re.fullmatch(r'[0-9]+', str(reward_cycle)) or int(reward_cycle) < 1:
                raise PlatformError('Ciclo de recompensa inválido.')
            reward_cycle = int(reward_cycle)
        else:
            reward_cycle = None
        quantity = 1
        operation_key = text(operation_key or uid(), 'Operación', 80)
        with self.repo.transaction() as db:
            self.authorize_operator(db, bid, actor_id)
            previous = db.execute('SELECT * FROM movements WHERE business_id=? AND operation_key=?',
                                  (bid, operation_key)).fetchone()
            if previous:
                if (previous['card_id'], previous['kind']) != (cid, kind):
                    raise PlatformError('La operación ya se utilizó para otros datos.')
                return 'repeated'
            card = self._card(db, bid, cid)
            from services.loyalty_programs import LoyaltyPrograms
            loyalty = LoyaltyPrograms(self)
            target_cycle = card['cycle']
            if kind == 'stamp':
                published = db.execute('SELECT published FROM programs WHERE business_id=?', (bid,)).fetchone()
                current = json.loads(published['published']) if published and published['published'] else {}
                if program_expired(current):
                    raise PlatformError('El programa caducó el ' + date.fromisoformat(current['valid_until']).strftime('%d/%m/%Y')
                                        + '. Crea un nuevo programa para seguir dando sellos.')
                if card['redeemed']:
                    raise PlatformError('Esta recompensa ya fue entregada.')
                if card['stamps'] >= card['goal']:
                    raise PlatformError('Tarjeta completa: entrega la recompensa.')
            else:
                target_cycle = reward_cycle or card['cycle']
                if target_cycle == card['cycle']:
                    if card['redeemed']:
                        raise PlatformError('Esta recompensa ya fue entregada.')
                    if card['stamps'] < card['goal']:
                        raise PlatformError('Todavía faltan sellos para entregar la recompensa.')
                    loyalty.reward(db, card)
                reward = db.execute('''SELECT id FROM earned_rewards
                    WHERE business_id=? AND card_id=? AND cycle=? AND status='pending' ''',
                    (bid, cid, target_cycle)).fetchone()
                if not reward:
                    raise PlatformError('Esa recompensa no está disponible o ya fue entregada.')
            day = datetime.now().astimezone().date().isoformat()
            if kind == 'stamp' and db.execute('''SELECT 1 FROM movements
                WHERE business_id=? AND card_id=? AND kind='stamp' AND day=? AND test=0''', (bid, cid, day)).fetchone():
                raise PlatformError('Ya recibió un sello hoy. Máximo uno por día.')
            try:
                db.execute('INSERT INTO movements VALUES(?,?,?,?,?,?,?,?,?,?,?)',
                           (uid(), bid, cid, kind, day, actor_id, now(), quantity, target_cycle, 0, operation_key))
            except sqlite3.IntegrityError:
                raise PlatformError('Operación ya registrada hoy. Máximo un sello diario.') from None
            if kind == 'stamp':
                field = 'stamps=stamps+1'
            else:
                field = 'redeemed=1' if target_cycle == card['cycle'] else 'redeemed=redeemed'
            db.execute(f'''UPDATE cards SET {field},version=version+1,wallet_state=?,next_attempt=0
                WHERE business_id=? AND id=?''', ('pending' if self.config.mode == 'real' else 'disabled', bid, cid))
            if kind == 'redeem':
                db.execute('''UPDATE earned_rewards SET status='redeemed',redeemed_at=?
                    WHERE business_id=? AND card_id=? AND cycle=? AND status='pending' ''',
                           (now(), bid, cid, target_cycle))
                if target_cycle == card['cycle']:
                    # La recompensa ya se entregó: el ciclo siguiente empieza sin pasos extra.
                    self._start_cycle(db, self._card(db, bid, cid), actor_id, test=False)
            else:
                loyalty.reward(db, self._card(db, bid, cid))
            self.event(db, bid, cid, kind)
            self.queue_card(db, bid, cid)
            if kind == 'stamp' and card['stamps'] + 1 == card['goal']:
                self.event(db, bid, cid, 'reward_earned')
        return kind

    def _start_cycle(self, db, card, actor_id, *, test):
        bid, cid = card['business_id'], card['id']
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
            object_id = None if card.get('test_batch') else card['object_id']  # los de prueba nunca existieron en Google
            if not object_id and self.config.mode == 'real' and class_id and not card.get('test_batch'):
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
            db.execute('DELETE FROM message_recipients WHERE business_id=? AND card_id=?', (bid, cid))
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

    def dashboard(self, bid):
        """Resumen del inicio: cifras y datos de gráficas, calculados en SQL. Sin mensajería."""
        from datetime import date, timedelta
        today = date.today()
        since30 = (today - timedelta(days=29)).isoformat()
        since7 = (today - timedelta(days=6)).isoformat()
        since8w = (today - timedelta(days=55)).isoformat()
        with self.repo.read() as db:
            customers = db.execute('''SELECT COUNT(*) AS total,
                COALESCE(SUM(CASE WHEN created_at>=? THEN 1 ELSE 0 END),0) AS new30,
                COALESCE(SUM(CASE WHEN redeemed=0 AND stamps>=goal THEN 1 ELSE 0 END),0) AS ready,
                COALESCE(SUM(CASE WHEN redeemed=0 AND stamps=0 THEN 1 ELSE 0 END),0) AS empty,
                COALESCE(SUM(CASE WHEN redeemed=0 AND stamps>0 AND stamps<goal THEN 1 ELSE 0 END),0) AS growing
                FROM cards WHERE business_id=?''', (since30, bid)).fetchone()
            by_day = {r['day']: r['n'] for r in db.execute(
                '''SELECT day,SUM(quantity) AS n FROM movements WHERE business_id=? AND kind='stamp'
                AND test=0 AND day>=? GROUP BY day''', (bid, since8w))}
            joined = [r[0][:10] for r in db.execute(
                'SELECT created_at FROM cards WHERE business_id=? AND created_at>=?', (bid, since8w))]
            active = db.execute('''SELECT COUNT(DISTINCT card_id) FROM movements WHERE business_id=?
                AND kind='stamp' AND day>=?''', (bid, since30)).fetchone()[0]
            redeemed = db.execute("SELECT COUNT(*) FROM earned_rewards WHERE business_id=? AND status='redeemed'",
                                  (bid,)).fetchone()[0]
            near = [dict(r) for r in db.execute('''SELECT id,name,stamps,goal FROM cards
                WHERE business_id=? AND redeemed=0 AND stamps<goal AND goal-stamps<=2 AND stamps>0
                ORDER BY goal-stamps,stamps DESC,name LIMIT 5''', (bid,))]
        series = [{'day': (today - timedelta(days=i)).isoformat(),
                   'n': by_day.get((today - timedelta(days=i)).isoformat(), 0)} for i in range(13, -1, -1)]
        # Visitas por día de la semana (últimas 8 semanas).
        names = ('Lun', 'Mar', 'Mié', 'Jue', 'Vie', 'Sáb', 'Dom')
        weekday = [0] * 7
        for day, n in by_day.items():
            weekday[date.fromisoformat(day).weekday()] += n
        weekdays = [{'label': names[i], 'n': weekday[i]} for i in range(7)]
        # Clientes nuevos por semana (últimas 8 semanas, la última termina hoy).
        weekly = [0] * 8
        for day in joined:
            index = (date.fromisoformat(day) - (today - timedelta(days=55))).days // 7
            if 0 <= index < 8:
                weekly[index] += 1
        weeks = [{'label': (today - timedelta(days=55 - 7 * i)).strftime('%d/%m'), 'n': weekly[i]} for i in range(8)]
        peak_week = max(weekly + [1])
        points = [(round(10 + i * (280 / 7), 1), round(85 - 70 * w / peak_week, 1)) for i, w in enumerate(weekly)]
        # Anillo de estados (circunferencia = 100).
        total = customers['empty'] + customers['growing'] + customers['ready']
        donut, offset = [], 0.0
        for key, label in (('growing', 'En progreso'), ('ready', 'Listas para entregar'), ('empty', 'Sin sellos')):
            value = customers[key]
            share = round(100 * value / total, 1) if total else 0
            donut.append({'key': key, 'label': label, 'n': value, 'share': share, 'offset': round(-offset, 1)})
            offset += share
        return {'customers': customers['total'], 'new30': customers['new30'], 'ready': customers['ready'],
                'active30': active, 'stamps30': sum(v for k, v in by_day.items() if k >= since30),
                'stamps7': sum(v for k, v in by_day.items() if k >= since7),
                'redeemed': redeemed, 'near': near, 'series': series,
                'peak': max([d['n'] for d in series] + [1]),
                'weekdays': weekdays, 'weekday_peak': max(weekday + [1]),
                'weeks': weeks, 'week_points': points, 'week_line': ' '.join(f'{x},{y}' for x, y in points),
                'week_peak': peak_week, 'donut': donut, 'donut_total': total}

    def card_count(self, bid):
        with self.repo.read() as db:
            return db.execute('SELECT COUNT(*) FROM cards WHERE business_id=?', (bid,)).fetchone()[0]

    def has_activity(self, bid):
        """Hay historial de sellos o canjes: el programa ya no se puede cambiar en silencio."""
        with self.repo.read() as db:
            return db.execute('''SELECT 1 FROM cards WHERE business_id=?
                AND (stamps>0 OR redeemed=1) LIMIT 1''', (bid,)).fetchone() is not None

    def update_customer(self, bid, cid, data):
        name = text(data.get('name', ''), 'Nombre', 80)
        number = phone(data.get('phone', ''))
        email = email_address(data.get('email', ''))
        try:
            with self.repo.transaction() as db:
                card = self._card(db, bid, cid)
                birth = clean_birth(data.get('birth_date', ''), required=False) or (card['birth_date'] or '')
                digest = hashlib.sha256(data.get('recovery_code', '').encode()).hexdigest()
                from_customer = str(data.get('actor_id') or '').startswith('self:')
                # El propio cliente prueba quién es para cambiar su teléfono; el comercio no necesita hacerlo.
                if from_customer and number != card['phone'] and not (
                        hmac.compare_digest(digest, card['recovery_hash'])):
                    raise PlatformError('Para cambiar el teléfono necesitas tu código privado de recuperación.')
                db.execute('''UPDATE cards SET name=?,phone=?,email=?,birth_date=?,version=version+1,
                    wallet_state=?,next_attempt=0 WHERE business_id=? AND id=?''',
                    (name, number, email, birth or None,
                     'pending' if self.config.mode == 'real' else 'disabled', bid, cid))
                self.queue_card(db, bid, cid)
                changed = {key: value for key, value in
                           (('name', name), ('phone', number), ('email', email), ('birth_date', birth))
                           if str(card[key] or '') != value}
                if changed:
                    db.execute('''INSERT INTO customer_audit(id,business_id,card_id,actor_id,kind,detail,created_at)
                        VALUES(?,?,?,?,?,?,?)''',
                        (uid(), bid, cid, data.get('actor_id') or '', 'profile',
                         json.dumps({'fields': sorted(changed)}), now()))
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

    def cycle_starts(self, bid, cid):
        with self.repo.read() as db:
            return [dict(r) for r in db.execute('SELECT * FROM cycle_resets WHERE business_id=? AND card_id=? ORDER BY cycle DESC', (bid, cid))]
