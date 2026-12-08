"""Esquemas históricos preservados para migración y fixtures de compatibilidad."""

SCHEMA = '''
CREATE TABLE IF NOT EXISTS businesses (
 id TEXT PRIMARY KEY, name TEXT NOT NULL, slug TEXT NOT NULL UNIQUE,
 active INTEGER NOT NULL DEFAULT 1, communications INTEGER NOT NULL DEFAULT 0,
 created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS users (
 id TEXT PRIMARY KEY, email TEXT NOT NULL UNIQUE, password_hash TEXT NOT NULL,
 role TEXT NOT NULL CHECK(role IN ('admin','business')),
 business_id TEXT REFERENCES businesses(id),
 CHECK((role='admin' AND business_id IS NULL) OR (role='business' AND business_id IS NOT NULL)));
CREATE TABLE IF NOT EXISTS programs (
 business_id TEXT PRIMARY KEY REFERENCES businesses(id), draft TEXT NOT NULL,
 published TEXT, revision INTEGER NOT NULL DEFAULT 0, class_id TEXT UNIQUE,
 wallet_revision INTEGER NOT NULL DEFAULT 0, wallet_error TEXT,
 lease_until INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS cards (
 id TEXT PRIMARY KEY, business_id TEXT NOT NULL REFERENCES businesses(id),
 name TEXT NOT NULL, phone TEXT NOT NULL, recovery_hash TEXT NOT NULL,
 consent_at TEXT NOT NULL, marketing INTEGER NOT NULL DEFAULT 0,
 stamps INTEGER NOT NULL DEFAULT 0, redeemed INTEGER NOT NULL DEFAULT 0,
 goal INTEGER NOT NULL, created_at TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1,
 object_id TEXT UNIQUE, wallet_state TEXT NOT NULL DEFAULT 'disabled',
 wallet_version INTEGER NOT NULL DEFAULT 0, wallet_error TEXT,
 has_users INTEGER NOT NULL DEFAULT 0, last_sync TEXT,
 attempts INTEGER NOT NULL DEFAULT 0, next_attempt INTEGER NOT NULL DEFAULT 0,
 lease_until INTEGER NOT NULL DEFAULT 0,
 UNIQUE(business_id,phone), UNIQUE(business_id,id));
CREATE TABLE IF NOT EXISTS program_versions (
 business_id TEXT NOT NULL REFERENCES businesses(id), revision INTEGER NOT NULL,
 design TEXT NOT NULL, PRIMARY KEY(business_id,revision));
CREATE TABLE IF NOT EXISTS movements (
 id TEXT PRIMARY KEY, business_id TEXT NOT NULL, card_id TEXT NOT NULL,
 kind TEXT NOT NULL CHECK(kind IN ('stamp','redeem')), day TEXT NOT NULL,
 actor_id TEXT NOT NULL REFERENCES users(id), created_at TEXT NOT NULL,
 FOREIGN KEY(business_id,card_id) REFERENCES cards(business_id,id),
 UNIQUE(business_id,card_id,kind,day));
CREATE TABLE IF NOT EXISTS events (
 id TEXT PRIMARY KEY, business_id TEXT NOT NULL, card_id TEXT NOT NULL,
 kind TEXT NOT NULL, created_at TEXT NOT NULL,
 FOREIGN KEY(business_id,card_id) REFERENCES cards(business_id,id));
CREATE TABLE IF NOT EXISTS notifications (
 id TEXT PRIMARY KEY, event_id TEXT NOT NULL UNIQUE REFERENCES events(id),
 channel TEXT NOT NULL DEFAULT 'whatsapp', template TEXT NOT NULL,
 status TEXT NOT NULL DEFAULT 'blocked_provider', attempts INTEGER NOT NULL DEFAULT 0,
 next_attempt INTEGER NOT NULL DEFAULT 0, last_error TEXT);
CREATE TABLE IF NOT EXISTS auth_attempts (
 key TEXT PRIMARY KEY, count INTEGER NOT NULL, window INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS media (
 filename TEXT PRIMARY KEY, business_id TEXT NOT NULL REFERENCES businesses(id));
CREATE TABLE IF NOT EXISTS consents (
 id TEXT PRIMARY KEY, business_id TEXT NOT NULL, card_id TEXT NOT NULL,
 kind TEXT NOT NULL, accepted INTEGER NOT NULL, version TEXT NOT NULL, created_at TEXT NOT NULL,
 FOREIGN KEY(business_id,card_id) REFERENCES cards(business_id,id));
CREATE TABLE IF NOT EXISTS message_templates (
 business_id TEXT NOT NULL REFERENCES businesses(id), name TEXT NOT NULL,
 channel TEXT NOT NULL DEFAULT 'whatsapp', body TEXT NOT NULL,
 provider_template_id TEXT, approved INTEGER NOT NULL DEFAULT 0,
 PRIMARY KEY(business_id,name,channel));
CREATE TABLE IF NOT EXISTS notification_attempts (
 id TEXT PRIMARY KEY, notification_id TEXT NOT NULL REFERENCES notifications(id),
 created_at TEXT NOT NULL, outcome TEXT NOT NULL, error_code TEXT, provider_message_id TEXT);
CREATE INDEX IF NOT EXISTS cards_tenant ON cards(business_id,created_at);
CREATE INDEX IF NOT EXISTS movements_tenant ON movements(business_id,card_id);
CREATE INDEX IF NOT EXISTS cards_pending ON cards(wallet_state,next_attempt);
'''

CAMPAIGNS = '''
CREATE TABLE IF NOT EXISTS wallet_campaigns (
 id TEXT PRIMARY KEY, business_id TEXT NOT NULL REFERENCES businesses(id),
 actor_id TEXT NOT NULL REFERENCES users(id), header TEXT NOT NULL, body TEXT NOT NULL,
 created_at TEXT NOT NULL, confirmed_at TEXT, UNIQUE(business_id,id));
CREATE TABLE IF NOT EXISTS wallet_recipients (
 id TEXT PRIMARY KEY, campaign_id TEXT NOT NULL,
 business_id TEXT NOT NULL, card_id TEXT NOT NULL, object_id TEXT NOT NULL,
 status TEXT NOT NULL DEFAULT 'draft', error TEXT, attempted_at INTEGER,
 lease_until INTEGER NOT NULL DEFAULT 0,
 FOREIGN KEY(business_id,card_id) REFERENCES cards(business_id,id),
 FOREIGN KEY(business_id,campaign_id) REFERENCES wallet_campaigns(business_id,id),
 UNIQUE(campaign_id,card_id));
CREATE INDEX IF NOT EXISTS recipient_quota ON wallet_recipients(card_id,attempted_at);
CREATE TABLE IF NOT EXISTS cycle_resets (
 id TEXT PRIMARY KEY, business_id TEXT NOT NULL, card_id TEXT NOT NULL, cycle INTEGER NOT NULL,
 actor_id TEXT NOT NULL REFERENCES users(id), created_at TEXT NOT NULL,
 FOREIGN KEY(business_id,card_id) REFERENCES cards(business_id,id),
 UNIQUE(business_id,card_id,cycle));
'''

