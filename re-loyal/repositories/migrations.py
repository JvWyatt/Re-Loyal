"""Migraciones por versión, atómicas y con backup consistente antes del cambio."""
from pathlib import Path
import sqlite3
from uuid import uuid4

from repositories.schema import SCHEMA, CAMPAIGNS

CURRENT_VERSION = 11

JOBS = '''
CREATE TABLE wallet_jobs (
 id TEXT PRIMARY KEY, kind TEXT NOT NULL CHECK(kind IN ('program','card','revoke','message')),
 business_id TEXT NOT NULL REFERENCES businesses(id), card_id TEXT,
 payload TEXT NOT NULL DEFAULT '{}', dedupe_key TEXT NOT NULL UNIQUE,
 status TEXT NOT NULL DEFAULT 'queued' CHECK(status IN ('queued','running','done','failed','uncertain','cancelled')),
 attempts INTEGER NOT NULL DEFAULT 0, available_at INTEGER NOT NULL DEFAULT 0,
 lease_until INTEGER NOT NULL DEFAULT 0, claimed_by TEXT, last_error TEXT,
 created_at TEXT NOT NULL, updated_at TEXT NOT NULL);
CREATE INDEX wallet_jobs_ready ON wallet_jobs(status,available_at,lease_until);
CREATE INDEX wallet_jobs_card ON wallet_jobs(business_id,card_id);
CREATE TABLE worker_heartbeats (
 id TEXT PRIMARY KEY, pid INTEGER NOT NULL, build TEXT NOT NULL, last_seen INTEGER NOT NULL);
'''


def statements(db, script):
    # Nuestros DDL no contienen triggers ni literales con punto y coma.
    # No usar executescript: haría commit implícito rompiendo rollback.
    for statement in script.split(';'):
        if statement.strip():
            db.execute(statement)


def _upgrade(db, target):
    if target == 1:
        statements(db, SCHEMA)
    elif target == 2:
        db.execute('ALTER TABLE cards ADD COLUMN cycle INTEGER NOT NULL DEFAULT 1')
        db.execute('ALTER TABLE cards ADD COLUMN wallet_consent INTEGER NOT NULL DEFAULT 0')
        db.execute('ALTER TABLE movements RENAME TO movements_v1')
        db.execute('''CREATE TABLE movements (
            id TEXT PRIMARY KEY, business_id TEXT NOT NULL, card_id TEXT NOT NULL,
            kind TEXT NOT NULL CHECK(kind IN ('stamp','redeem')), day TEXT NOT NULL,
            actor_id TEXT NOT NULL REFERENCES users(id), created_at TEXT NOT NULL,
            quantity INTEGER NOT NULL DEFAULT 1 CHECK(quantity>0),
            cycle INTEGER NOT NULL DEFAULT 1, test INTEGER NOT NULL DEFAULT 0,
            operation_key TEXT NOT NULL,
            FOREIGN KEY(business_id,card_id) REFERENCES cards(business_id,id),
            UNIQUE(business_id,operation_key))''')
        db.execute('''INSERT INTO movements SELECT id,business_id,card_id,kind,day,actor_id,
            created_at,1,1,0,id FROM movements_v1''')
        db.execute('DROP TABLE movements_v1')
        db.execute('''CREATE UNIQUE INDEX movement_daily ON movements
            (business_id,card_id,kind,day,cycle) WHERE test=0''')
        db.execute('CREATE INDEX movements_tenant ON movements(business_id,card_id)')
    elif target == 3:
        statements(db, CAMPAIGNS)
        db.execute('ALTER TABLE cycle_resets ADD COLUMN test INTEGER NOT NULL DEFAULT 1')
        db.execute('''CREATE TABLE wallet_revocations (
            id TEXT PRIMARY KEY, business_id TEXT NOT NULL REFERENCES businesses(id),
            card_id TEXT NOT NULL UNIQUE, object_id TEXT NOT NULL UNIQUE, class_id TEXT NOT NULL,
            actor_id TEXT NOT NULL REFERENCES users(id), created_at TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'pending', error TEXT, attempts INTEGER NOT NULL DEFAULT 0,
            next_attempt INTEGER NOT NULL DEFAULT 0)''')
    elif target == 4:
        statements(db, JOBS)
    elif target == 5:
        db.execute("ALTER TABLE wallet_campaigns ADD COLUMN message_type TEXT NOT NULL DEFAULT 'TEXT_AND_NOTIFY' CHECK(message_type IN ('TEXT','TEXT_AND_NOTIFY'))")
    elif target == 6:
        statements(db, '''
        CREATE TABLE loyalty_terms(id TEXT PRIMARY KEY,business_id TEXT NOT NULL REFERENCES businesses(id),
          body TEXT NOT NULL,created_at TEXT NOT NULL,source TEXT NOT NULL);
        ALTER TABLE programs ADD COLUMN terms_id TEXT REFERENCES loyalty_terms(id);
        ALTER TABLE cards ADD COLUMN terms_id TEXT REFERENCES loyalty_terms(id);
        ALTER TABLE cards ADD COLUMN email TEXT;
        ALTER TABLE cards ADD COLUMN credit INTEGER NOT NULL DEFAULT 0;
        CREATE TABLE earned_rewards(id TEXT PRIMARY KEY,business_id TEXT NOT NULL,card_id TEXT NOT NULL,
          cycle INTEGER NOT NULL,terms TEXT NOT NULL,status TEXT NOT NULL DEFAULT 'pending'
          CHECK(status IN ('pending','redeemed','expired')),earned_at TEXT,redeemed_at TEXT,source TEXT NOT NULL,
          FOREIGN KEY(business_id,card_id) REFERENCES cards(business_id,id),UNIQUE(card_id,cycle));
        CREATE TABLE card_archive(id TEXT PRIMARY KEY,business_id TEXT NOT NULL,card_id TEXT NOT NULL,
          cycle INTEGER NOT NULL,stamps INTEGER NOT NULL,terms TEXT NOT NULL,reason TEXT NOT NULL,
          actor_id TEXT,created_at TEXT NOT NULL,operation_id TEXT,
          FOREIGN KEY(business_id,card_id) REFERENCES cards(business_id,id),UNIQUE(card_id,cycle));
        CREATE TABLE customer_audit(id TEXT PRIMARY KEY,business_id TEXT NOT NULL,card_id TEXT NOT NULL,
          actor_id TEXT NOT NULL,kind TEXT NOT NULL,detail TEXT NOT NULL,created_at TEXT NOT NULL,
          FOREIGN KEY(business_id,card_id) REFERENCES cards(business_id,id));
        CREATE TABLE loyalty_transitions(id TEXT PRIMARY KEY,business_id TEXT NOT NULL REFERENCES businesses(id),
          actor_id TEXT,policy TEXT NOT NULL,reason TEXT NOT NULL,affected INTEGER NOT NULL,created_at TEXT NOT NULL);
        CREATE TABLE loyalty_promotions(id TEXT PRIMARY KEY,business_id TEXT NOT NULL REFERENCES businesses(id),
          name TEXT NOT NULL,body TEXT NOT NULL,start_at TEXT NOT NULL,end_at TEXT NOT NULL,timezone TEXT NOT NULL,
          recurrence TEXT NOT NULL CHECK(recurrence IN ('none','monthly')),policy TEXT NOT NULL
          CHECK(policy IN ('finish','carry','reset')),state TEXT NOT NULL DEFAULT 'scheduled',
          period INTEGER NOT NULL DEFAULT -1,base_body TEXT,actor_id TEXT NOT NULL,created_at TEXT NOT NULL);
        ALTER TABLE programs ADD COLUMN promotion_id TEXT;
        ALTER TABLE wallet_campaigns ADD COLUMN expires_at TEXT;
        CREATE TABLE push_subscriptions(id TEXT PRIMARY KEY,business_id TEXT NOT NULL,card_id TEXT NOT NULL,
          endpoint_hash TEXT NOT NULL,subscription TEXT NOT NULL,created_at TEXT NOT NULL,
          FOREIGN KEY(business_id,card_id) REFERENCES cards(business_id,id),UNIQUE(card_id,endpoint_hash));
        CREATE TABLE push_campaigns(id TEXT PRIMARY KEY,business_id TEXT NOT NULL REFERENCES businesses(id),
          actor_id TEXT NOT NULL,header TEXT NOT NULL,body TEXT NOT NULL,created_at TEXT NOT NULL,
          expires_at TEXT NOT NULL,confirmed_at TEXT);
        CREATE TABLE push_recipients(id TEXT PRIMARY KEY,campaign_id TEXT NOT NULL REFERENCES push_campaigns(id),
          business_id TEXT NOT NULL,card_id TEXT NOT NULL,status TEXT NOT NULL DEFAULT 'draft',error TEXT,
          FOREIGN KEY(business_id,card_id) REFERENCES cards(business_id,id),UNIQUE(campaign_id,card_id));
        CREATE TABLE push_deliveries(id TEXT PRIMARY KEY,recipient_id TEXT NOT NULL REFERENCES push_recipients(id),
          subscription_id TEXT NOT NULL REFERENCES push_subscriptions(id),status TEXT NOT NULL DEFAULT 'queued',
          UNIQUE(recipient_id,subscription_id));
        ''')
        # Snapshot de la situación actual, no reconstrucción ficticia de condiciones antiguas.
        import json
        from datetime import datetime, timezone
        stamp = datetime.now(timezone.utc).isoformat()
        for bid, published in db.execute('SELECT business_id,published FROM programs WHERE published IS NOT NULL').fetchall():
            terms = json.loads(published)
            tid = uuid4().hex
            db.execute('INSERT INTO loyalty_terms VALUES(?,?,?,?,?)',(tid,bid,json.dumps(terms),stamp,'legacy_snapshot'))
            db.execute('UPDATE programs SET terms_id=? WHERE business_id=?',(tid,bid))
            db.execute('UPDATE cards SET terms_id=? WHERE business_id=?',(tid,bid))
            for cid,cycle,goal,redeemed in db.execute('SELECT id,cycle,goal,redeemed FROM cards WHERE business_id=? AND stamps>=goal',(bid,)).fetchall():
                snapshot = dict(terms,goal=goal)
                db.execute('''INSERT INTO earned_rewards(id,business_id,card_id,cycle,terms,status,earned_at,redeemed_at,source)
                    VALUES(?,?,?,?,?,?,?,?,?)''',
                    (uuid4().hex,bid,cid,cycle,json.dumps(snapshot),'redeemed' if redeemed else 'pending',None,None,'legacy_snapshot'))
        # Ampliar tipos sin perder IDs, estados o leases de trabajos ya registrados.
        db.execute('ALTER TABLE wallet_jobs RENAME TO wallet_jobs_old')
        script = JOBS.split('CREATE TABLE worker_heartbeats')[0]
        script = script.replace("'revoke','message'","'revoke','message','push','cleanup'")
        db.execute('DROP INDEX wallet_jobs_ready');db.execute('DROP INDEX wallet_jobs_card')
        statements(db,script)
        db.execute('INSERT INTO wallet_jobs SELECT * FROM wallet_jobs_old')
        db.execute('DROP TABLE wallet_jobs_old')
    elif target == 7:
        # Empleados: columnas aditivas. No se reconstruye `users`, así que ninguna cuenta,
        # ID ni referencia (movimientos, auditoría) cambia; todas las cuentas actuales son propietarias.
        db.execute("ALTER TABLE users ADD COLUMN access TEXT NOT NULL DEFAULT 'owner' CHECK(access IN ('owner','staff'))")
        db.execute('ALTER TABLE users ADD COLUMN disabled INTEGER NOT NULL DEFAULT 0')
    elif target == 8:
        # Huella de lo ya enviado a Google (versión del mapper + revisión): los cambios de plantilla
        # llegan a las tarjetas emitidas sin volver a emitirlas. `test_batch` marca datos de prueba.
        db.execute("ALTER TABLE programs ADD COLUMN wallet_digest TEXT NOT NULL DEFAULT ''")
        db.execute('ALTER TABLE cards ADD COLUMN test_batch TEXT')
        db.execute('CREATE INDEX cards_test_batch ON cards(test_batch) WHERE test_batch IS NOT NULL')
    elif target == 9:
        # Aditiva: no borra ni reescribe ninguna fila. Las tablas de mensajes antiguas
        # (wallet_campaigns, push_*, loyalty_promotions...) se conservan sin uso hasta una limpieza explícita.
        db.execute('ALTER TABLE cards ADD COLUMN birth_date TEXT')
        statements(db, '''
        CREATE INDEX cards_birth ON cards(business_id,birth_date) WHERE birth_date IS NOT NULL;
        CREATE TABLE message_drafts(id TEXT PRIMARY KEY,business_id TEXT NOT NULL REFERENCES businesses(id),
          actor_id TEXT NOT NULL REFERENCES users(id),segment TEXT NOT NULL,segment_params TEXT NOT NULL DEFAULT '{}',
          body TEXT NOT NULL,status TEXT NOT NULL DEFAULT 'draft' CHECK(status IN ('draft','prepared','sent')),
          segment_size INTEGER NOT NULL DEFAULT 0,created_at TEXT NOT NULL,prepared_at TEXT,
          UNIQUE(business_id,id));
        CREATE TABLE message_recipients(id TEXT PRIMARY KEY,draft_id TEXT NOT NULL,business_id TEXT NOT NULL,
          card_id TEXT NOT NULL,status TEXT NOT NULL DEFAULT 'selected',
          FOREIGN KEY(business_id,card_id) REFERENCES cards(business_id,id),
          FOREIGN KEY(business_id,draft_id) REFERENCES message_drafts(business_id,id),
          UNIQUE(draft_id,card_id));
        CREATE INDEX message_recipients_card ON message_recipients(business_id,card_id)
        ''')
    elif target == 10:
        # Aditiva: mensajes nativos de Google Wallet (cabecera, tipo y estado por destinatario)
        # y registro de renovaciones de programa. No se reescribe ninguna fila existente.
        statements(db, '''
        ALTER TABLE message_drafts ADD COLUMN header TEXT NOT NULL DEFAULT '';
        ALTER TABLE message_drafts ADD COLUMN notify INTEGER NOT NULL DEFAULT 1;
        ALTER TABLE message_drafts ADD COLUMN kind TEXT NOT NULL DEFAULT 'message';
        ALTER TABLE message_recipients ADD COLUMN message_id TEXT;
        ALTER TABLE message_recipients ADD COLUMN notify INTEGER NOT NULL DEFAULT 0;
        ALTER TABLE message_recipients ADD COLUMN error TEXT;
        ALTER TABLE message_recipients ADD COLUMN queued_at INTEGER NOT NULL DEFAULT 0;
        ALTER TABLE message_recipients ADD COLUMN attempted_at INTEGER;
        ALTER TABLE message_recipients ADD COLUMN lease_until INTEGER NOT NULL DEFAULT 0;
        ALTER TABLE message_recipients ADD COLUMN attempts INTEGER NOT NULL DEFAULT 0;
        CREATE INDEX message_recipients_quota ON message_recipients(card_id,queued_at);
        CREATE TABLE program_renewals(id TEXT PRIMARY KEY,business_id TEXT NOT NULL REFERENCES businesses(id),
          actor_id TEXT NOT NULL REFERENCES users(id),created_at TEXT NOT NULL,name TEXT NOT NULL,
          previous_terms_id TEXT,terms_id TEXT,affected INTEGER NOT NULL DEFAULT 0,
          with_progress INTEGER NOT NULL DEFAULT 0,rewards_kept INTEGER NOT NULL DEFAULT 0,draft_id TEXT);
        CREATE INDEX program_renewals_business ON program_renewals(business_id,created_at)
        ''')
    elif target == 11:
        # Un único mensaje temporal activo por tarjeta: marca de activo, caducidad y retirada con motivo.
        # No se borra nada; el último mensaje aceptado de cada tarjeta pasa a ser el activo.
        statements(db, '''
        ALTER TABLE message_drafts ADD COLUMN expires_on TEXT;
        ALTER TABLE message_recipients ADD COLUMN active INTEGER NOT NULL DEFAULT 0;
        ALTER TABLE message_recipients ADD COLUMN expires_at INTEGER;
        ALTER TABLE message_recipients ADD COLUMN retired_at INTEGER;
        ALTER TABLE message_recipients ADD COLUMN retired_reason TEXT;
        ALTER TABLE message_recipients ADD COLUMN retire_pending INTEGER NOT NULL DEFAULT 0;
        UPDATE message_recipients SET active=1 WHERE id IN (SELECT id FROM (SELECT id,ROW_NUMBER() OVER
          (PARTITION BY card_id ORDER BY queued_at DESC,rowid DESC) AS rn FROM message_recipients
          WHERE status='accepted') WHERE rn=1);
        CREATE INDEX message_recipients_active ON message_recipients(card_id) WHERE active=1
        ''')


def migrate(path, *, failpoint=None):
    path = Path(path)
    if path.is_symlink():
        raise ValueError('La base no puede ser un enlace simbólico.')
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists():
        path.touch(mode=0o600, exist_ok=False)
    backups = []
    with sqlite3.connect(path, timeout=15) as db:
        db.execute('PRAGMA foreign_keys=ON')
        tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if tables and not {'businesses','users','programs','cards','movements'}.issubset(tables):
            raise ValueError('Base no compatible. No se modificó el archivo.')
        version = db.execute('PRAGMA user_version').fetchone()[0]
        if version > CURRENT_VERSION:
            raise ValueError('Versión de base no compatible.')
        existing = bool(tables)
        while version < CURRENT_VERSION:
            db.execute('BEGIN IMMEDIATE')
            # Otro migrador pudo terminar mientras esperábamos el lock SQLite.
            current = db.execute('PRAGMA user_version').fetchone()[0]
            if current != version:
                db.rollback(); version = current
                continue
            target = version + 1
            try:
                if existing:
                    backup = path.with_name(path.stem + f'.pre-v{target}.sqlite3')
                    if backup.exists():
                        backup = path.with_name(path.stem + f'.pre-v{target}.{uuid4().hex}.sqlite3')
                    backup.touch(mode=0o600, exist_ok=False)
                    # El lock escritor ya impide cambios concurrentes, pero aún no alteramos datos.
                    with sqlite3.connect(path.resolve().as_uri() + '?mode=ro', uri=True) as source, sqlite3.connect(backup) as snapshot:
                        source.backup(snapshot)
                        if snapshot.execute('PRAGMA quick_check').fetchone()[0] != 'ok':
                            raise ValueError('No se pudo verificar la copia previa a migrar.')
                    backups.append(backup)
                _upgrade(db, target)
                if failpoint:
                    failpoint(db, target)
                if db.execute('PRAGMA foreign_key_check').fetchall():
                    raise ValueError('La migración produciría referencias inválidas.')
                db.execute(f'PRAGMA user_version={target}')
                db.commit(); version = target
            except Exception:
                db.rollback()
                raise
        db.execute('PRAGMA journal_mode=WAL')
    return backups
