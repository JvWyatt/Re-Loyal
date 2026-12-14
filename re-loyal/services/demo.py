"""Entorno de demostración: Gol Dorado con unos 10 clientes.

`restore_demo` construye una base nueva sin tocar la actual hasta el último paso:

1. Si existe una base con cuentas, las cuentas (con sus hashes de contraseña), el local, su
   programa y sus imágenes se copian tal cual. Nada de eso se modifica ni se regenera.
2. Si no existe, se crean las cuentas de demostración documentadas en `docs/demo.md`.
3. Se conservan los clientes reales con pase en Google (no son datos de demostración).
4. Se añaden clientes ficticios con cumpleaños, historial de sellos y una recompensa pendiente.
   Están marcados `test_batch='demo'`, así que nunca se sincronizan con Google Wallet.
5. La base anterior se archiva con una copia consistente antes de reemplazarla.
"""
import json
import os
import sqlite3
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from uuid import uuid4

from werkzeug.security import generate_password_hash

from domain.program import PlatformError, default_program
from repositories.migrations import migrate

DEMO_BATCH = 'demo'
DEMO_ACCOUNTS = (('admin@reloyal.test', 'Admin-Demo-2026!', 'admin'),
                 ('gol@reloyal.test', 'GolDorado-Demo-2026!', 'business'))

# (nombre, teléfono, días hasta su cumpleaños, edad, sellos (se limita a la meta), hace cuántos días se registró)
DEMO_CUSTOMERS = (
    ('Camila Rojas', '+54 9 11 5555 0101', 2, 29, 6, 40),
    ('Mateo Fernández', '+54 9 11 5555 0102', 0, 34, 3, 35),
    ('Valentina Gómez', '+54 9 11 5555 0103', 9, 26, 99, 30),
    ('Santiago Pérez', '+54 9 11 5555 0104', 21, 41, 5, 28),
    ('Lucía Herrera', '+54 9 11 5555 0105', 120, 31, 2, 20),
    ('Joaquín Silva', '+54 9 11 5555 0106', 200, 23, 1, 6),
    ('Martina Castro', '+54 9 11 5555 0107', 45, 38, 4, 4),
    ('Benjamín Ortiz', '+54 9 11 5555 0108', 300, 27, 0, 2),
    ('Sofía Mendoza', '+54 9 11 5555 0109', 5, 33, 7, 25),
)


def _stamp(moment):
    return moment.astimezone(timezone.utc).isoformat()


def _birthday_from(today, days_ahead, age):
    target = today + timedelta(days=days_ahead)
    try:
        return target.replace(year=target.year - age).isoformat()
    except ValueError:  # 29 de febrero
        return date(target.year - age, 2, 28).isoformat()


def _copy_rows(src, dst, table, where='', params=()):
    columns = [r[1] for r in dst.execute(f'PRAGMA table_info({table})')]
    present = {r[1] for r in src.execute(f'PRAGMA table_info({table})')}
    columns = [c for c in columns if c in present]
    if not columns:
        return 0
    names = ','.join(columns)
    rows = src.execute(f'SELECT {names} FROM {table} {where}', params).fetchall()
    for row in rows:
        dst.execute(f'INSERT OR IGNORE INTO {table}({names}) VALUES({",".join("?" * len(columns))})', tuple(row))
    return len(rows)


def _copy_accounts(src, dst):
    """Cuentas, local, programa y medios copiados sin cambiar ni un byte de las credenciales."""
    users = src.execute("SELECT * FROM users WHERE access='owner' AND disabled=0").fetchall()
    business_ids = {u['business_id'] for u in users if u['business_id']}
    if not users or not business_ids:
        return None
    for bid in business_ids:
        for table, column in (('businesses', 'id'), ('programs', 'business_id'), ('loyalty_terms', 'business_id'),
                              ('program_versions', 'business_id'), ('media', 'business_id')):
            _copy_rows(src, dst, table, f'WHERE {column}=?', (bid,))
    _copy_rows(src, dst, 'users', "WHERE access='owner' AND disabled=0")
    return sorted(business_ids)


def _copy_real_customers(src, dst, business_id):
    """Clientes reales (con pase en Google): se conservan con todo su historial."""
    kept = [r['id'] for r in src.execute(
        'SELECT id FROM cards WHERE business_id=? AND test_batch IS NULL', (business_id,))]
    for cid in kept:
        _copy_rows(src, dst, 'cards', 'WHERE business_id=? AND id=?', (business_id, cid))
        for table in ('movements', 'events', 'consents', 'earned_rewards', 'card_archive',
                      'customer_audit', 'cycle_resets'):
            _copy_rows(src, dst, table, 'WHERE business_id=? AND card_id=?', (business_id, cid))
        _copy_rows(src, dst, 'wallet_revocations', 'WHERE business_id=? AND card_id=?', (business_id, cid))
    return kept


def _seed_accounts(dst):
    business = uuid4().hex
    dst.execute('INSERT INTO businesses(id,name,slug,created_at) VALUES(?,?,?,?)',
                (business, 'Gol Dorado', 'gol-dorado', _stamp(datetime.now())))
    dst.execute('INSERT INTO programs(business_id,draft) VALUES(?,?)',
                (business, json.dumps(default_program())))
    for email, password, role in DEMO_ACCOUNTS:
        dst.execute('INSERT INTO users(id,email,password_hash,role,business_id) VALUES(?,?,?,?,?)',
                    (uuid4().hex, email, generate_password_hash(password), role,
                     business if role == 'business' else None))
    return [business]


def _publish_if_needed(store, business_id):
    with store.repo.read() as db:
        published = db.execute('SELECT published FROM programs WHERE business_id=?', (business_id,)).fetchone()
    if not published or not published['published']:
        store.publish(business_id)


def _add_demo_customers(store, business_id, today=None):
    today = today or date.today()
    with store.repo.read() as db:
        owner = db.execute("SELECT id FROM users WHERE business_id=? AND access='owner' ORDER BY rowid",
                           (business_id,)).fetchone()['id']
        existing = {r['phone'] for r in db.execute('SELECT phone FROM cards WHERE business_id=?', (business_id,))}
    created = 0
    for name, number, days, age, stamps, registered in DEMO_CUSTOMERS:
        digits = ''.join(ch for ch in number if ch.isdigit())
        if digits in existing:
            continue
        cid, _ = store.enroll(business_id, {'name': name, 'phone': number, 'consent': 'yes',
                                             'birth_date': _birthday_from(today, days, age)},
                              test_batch=DEMO_BATCH)
        joined = datetime.now(timezone.utc) - timedelta(days=registered)
        with store.repo.transaction() as db:
            goal = db.execute('SELECT goal FROM cards WHERE id=?', (cid,)).fetchone()['goal']
            stamps = min(stamps, goal)
            db.execute('UPDATE cards SET created_at=?,consent_at=?,stamps=? WHERE id=?',
                       (_stamp(joined), _stamp(joined), stamps, cid))
            # Una visita por día, terminando ayer o hoy, para que la gráfica del inicio tenga datos.
            for index in range(stamps):
                day = today - timedelta(days=(stamps - index) * 2 - (1 if index % 2 else 0))
                if day < joined.date():
                    day = joined.date()
                moment = datetime.combine(day, datetime.min.time(), tzinfo=timezone.utc) + timedelta(hours=17)
                try:
                    db.execute('INSERT INTO movements VALUES(?,?,?,?,?,?,?,?,?,?,?)',
                               (uuid4().hex, business_id, cid, 'stamp', day.isoformat(), owner,
                                _stamp(moment), 1, 1, 0, f'demo-{cid}-{index}'))
                except sqlite3.IntegrityError:
                    continue
            if stamps >= goal:
                card = dict(db.execute('SELECT * FROM cards WHERE id=?', (cid,)).fetchone())
                from services.loyalty_programs import LoyaltyPrograms
                LoyaltyPrograms(store).reward(db, card)
            db.execute('UPDATE cards SET stamps=(SELECT COALESCE(SUM(quantity),0) FROM movements '
                       "WHERE card_id=cards.id AND kind='stamp' AND cycle=1) WHERE id=?", (cid,))
        created += 1
    return created


def restore_demo(settings, *, source=None, today=None):
    """Reemplaza la base de `settings.database` por la de demostración. Devuelve un resumen."""
    from services.platform_service import PlatformService
    target = Path(settings.database)
    source = Path(source) if source else target
    backup = None
    work = target.with_name(target.stem + '.nueva.sqlite3')
    for leftover in (work, Path(str(work) + '-wal'), Path(str(work) + '-shm')):
        leftover.unlink(missing_ok=True)

    old = None
    if source.is_file():
        old = sqlite3.connect(source.resolve().as_uri() + '?mode=ro', uri=True)
        old.row_factory = sqlite3.Row
        if old.execute('PRAGMA user_version').fetchone()[0] < 1:
            old.close()
            old = None
    try:
        if target.is_file():
            copias = target.parent / 'copias'
            copias.mkdir(parents=True, exist_ok=True, mode=0o700)
            backup = copias / f'platform-antes-de-demo-{datetime.now().strftime("%Y%m%d-%H%M%S")}.sqlite3'
            with sqlite3.connect(target.resolve().as_uri() + '?mode=ro', uri=True) as live, sqlite3.connect(backup) as copy:
                live.backup(copy)
                if copy.execute('PRAGMA quick_check').fetchone()[0] != 'ok':
                    raise PlatformError('La copia de respaldo no es válida. No se cambió nada.')
            os.chmod(backup, 0o600)
        migrate(work)
        dst = sqlite3.connect(work)
        dst.row_factory = sqlite3.Row
        dst.execute('PRAGMA foreign_keys=OFF')
        kept = []
        businesses = _copy_accounts(old, dst) if old is not None else None
        accounts_kept = businesses is not None
        if businesses is None:
            businesses = _seed_accounts(dst)
        elif 'cards' in {r[0] for r in old.execute("SELECT name FROM sqlite_master WHERE type='table'")}:
            kept = _copy_real_customers(old, dst, businesses[0])
        dst.commit()
        dst.close()
    finally:
        if old is not None:
            old.close()

    store = PlatformService(work, settings)
    _publish_if_needed(store, businesses[0])
    created = _add_demo_customers(store, businesses[0], today)
    check = sqlite3.connect(work, isolation_level=None)
    try:
        if check.execute('PRAGMA foreign_key_check').fetchall():
            raise PlatformError('La base de demostración tiene referencias inválidas. No se cambió nada.')
        busy, _, _ = check.execute('PRAGMA wal_checkpoint(TRUNCATE)').fetchone()
        if busy:
            raise PlatformError('No se pudo consolidar la base de demostración. No se cambió nada.')
    finally:
        check.close()
    for suffix in ('-wal', '-shm'):
        Path(str(work) + suffix).unlink(missing_ok=True)
    for suffix in ('-wal', '-shm'):
        Path(str(target) + suffix).unlink(missing_ok=True)
    os.replace(work, target)
    return {'accounts': 'conservadas' if accounts_kept else 'creadas', 'real_customers': len(kept),
            'demo_customers': created, 'backup': str(backup) if backup else None}
