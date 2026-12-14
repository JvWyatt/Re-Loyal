"""Pruebas de cantidades, ciclos, migración y cambios incrementales de UI."""
import json
import sqlite3

import pytest

from domain.program import PlatformError, default_program
from repositories.migrations import CURRENT_VERSION
from repositories.platform import SCHEMA, PlatformRepository
from tests.test_platform import platform, actor, enroll, login, post
from tests.test_wallet_platform import transport, setup










def test_migration_v1_keeps_history_and_ids(tmp_path):
    path=tmp_path/'legacy.sqlite3'
    with sqlite3.connect(path) as db:
        db.executescript(SCHEMA)
        db.execute('PRAGMA user_version=1')
        db.execute("INSERT INTO businesses(id,name,slug,created_at) VALUES('b','Local','local','old')")
        db.execute("INSERT INTO users VALUES('u','u@example.test','hash','business','b')")
        db.execute("INSERT INTO programs(business_id,draft) VALUES('b',?)",(json.dumps(default_program()),))
        db.execute('''INSERT INTO cards(id,business_id,name,phone,recovery_hash,consent_at,goal,created_at,stamps,object_id)
            VALUES('c','b','Alex','123456789','secret-hash','old',7,'old',1,'123.original')''')
        db.execute("INSERT INTO movements VALUES('m','b','c','stamp','2026-12-06','u','old')")
    PlatformRepository(path)
    PlatformRepository(path)  # La migración no se repite.
    with sqlite3.connect(path) as db:
        assert db.execute('PRAGMA user_version').fetchone()[0]==CURRENT_VERSION
        assert db.execute('SELECT id,stamps,object_id,cycle,wallet_consent FROM cards').fetchone()==('c',1,'123.original',1,0)
        assert db.execute('SELECT id,quantity,cycle,test,operation_key FROM movements').fetchone()==('m',1,1,0,'m')
        assert db.execute('PRAGMA foreign_key_check').fetchall()==[]
    with sqlite3.connect(tmp_path/'legacy.pre-v2.sqlite3') as db:
        assert db.execute('PRAGMA user_version').fetchone()[0]==1
        assert db.execute('SELECT COUNT(*) FROM movements').fetchone()[0]==1


def test_menu_closed_and_names_consistent(platform):
    app,store,bid=platform;business=app.test_client();login(business)
    html=business.get('/business/').get_data(as_text=True)
    assert 'RE-LOYAL' in html and 'RE<span>—</span>LOYAL' not in html
    assert 'aria-expanded="false"' in html and 'aria-controls="navigation-menu"' in html
    assert '<dialog class="menu-drawer sheet-on-mobile" id="navigation-menu"' in html
    assert 'managed_business' not in html and store.program(bid)['logo'] in html
    assert 'Prueba' not in html or 'Pruebas locales' in html
    assert b'Probar el ciclo' not in business.get('/business/scan').data


def test_admin_logo_and_business_isolation(platform):
    app,store,bid=platform
    other=store.create_business('Otro local','otro-local','another@example.test','Another-Demo-2026!')
    admin=app.test_client();login(admin,True)
    html=admin.get('/admin/').get_data(as_text=True)
    assert 'Otro local' in html and store.program(other)['logo'] in html
    business=app.test_client();login(business)
    html=business.get('/business/').get_data(as_text=True)
    assert 'Otro local' not in html


def test_existing_daily_rule_preserved(platform):
    _,store,bid=platform;store.publish(bid);cid,_=enroll(store,bid);aid=actor(store,bid)
    store.movement(bid,cid,'stamp',aid)
    with pytest.raises(PlatformError):store.movement(bid,cid,'stamp',aid)
    assert store.card(bid,cid)['stamps']==1
