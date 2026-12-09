"""Gestión cotidiana: acceso admin, borrado completo, ciclos y diseño simple."""
import io
import json
import sqlite3

import pytest
from PIL import Image

from app import create_app
from config import Config
from domain.program import PlatformError, contrast_color, validate_program
from services.card_art import render_card
from services.google_wallet import WalletError
from services.wallet_campaigns import WalletCampaigns
from tests.test_platform import platform, actor, enroll, login, post
from tests.test_wallet_platform import setup, transport


def test_delete_cleans_every_association_and_releases_phone(platform):
    app,store,bid=platform;store.publish(bid);cid,secret=enroll(store,bid);aid=actor(store,bid)
    store.movement(bid,cid,'stamp',aid)
    with store.repo.transaction() as db:
        notification=db.execute('SELECT id FROM notifications LIMIT 1').fetchone()[0]
        db.execute("INSERT INTO notification_attempts VALUES('attempt',?,'now','failed',NULL,NULL)",(notification,))
    assert not store.delete_customer(bid,cid,aid)
    assert store.cards(bid)==[] and store.totals(bid)=={'stamps':0,'rewards':0}
    with store.repo.transaction() as db:
        for table in ('cards','movements','events','notifications','notification_attempts','consents','wallet_recipients','cycle_resets'):
            assert db.execute(f'SELECT COUNT(*) FROM {table}').fetchone()[0]==0
        assert db.execute('PRAGMA foreign_key_check').fetchall()==[]
    new,new_secret=enroll(store,bid)
    assert new!=cid and new_secret!=secret
    with pytest.raises(PlatformError):store.recover(bid,'541112345678',secret)


def test_delete_requires_confirmation_and_tenant(platform):
    app,store,bid=platform;store.publish(bid);cid,_=enroll(store,bid)
    other=store.create_business('Otro','otro','other@delete.test','Another-Demo-2026!')
    with pytest.raises(PlatformError):store.delete_customer(bid,cid,actor(store,other))
    with pytest.raises(PlatformError):store.delete_customer(other,cid,actor(store,other))
    client=app.test_client();login(client)
    url=f'/business/customers/{cid}/delete'
    assert client.get(url).status_code==200
    assert len(store.cards(bid))==1
    assert post(client,url).status_code==400
    assert post(client,url,{'confirm':'wrong'}).status_code==400
    assert post(client,url,{'confirm':cid}).status_code==303
    assert not store.cards(bid)


def test_deleted_customer_session_can_start_again_and_duplicate_is_specific(platform):
    app,store,bid=platform;store.publish(bid);customer=app.test_client()
    customer.get('/p/gol-dorado')
    data={'name':'Alex','phone':'541112345678','consent':'yes'}
    assert post(customer,'/p/gol-dorado',data).status_code==303
    other=app.test_client();other.get('/p/gol-dorado')
    duplicate=post(other,'/p/gol-dorado',data)
    assert duplicate.status_code==409 and 'ya está registrado en este local' in duplicate.get_data(as_text=True)
    cid=store.cards(bid)[0]['id'];store.delete_customer(bid,cid,actor(store,bid))
    assert customer.get('/p/gol-dorado/card').status_code==302
    customer.get('/p/gol-dorado')
    assert post(customer,'/p/gol-dorado',data).status_code==303
    assert store.cards(bid)[0]['id']!=cid


def test_admin_manages_local_without_changing_role(platform):
    app,store,bid=platform;store.publish(bid);cid,_=enroll(store,bid)
    other=store.create_business('Otro local','otro','other@admin.test','Another-Demo-2026!')
    client=app.test_client();login(client,True)
    assert post(client,f'/admin/{bid}/manage').status_code==303
    html=client.get('/business/').get_data(as_text=True)
    assert 'Cuenta de administrador' in html and 'Volver a locales' in html
    assert post(client,f'/business/customers/{cid}/stamp').status_code==303
    with client.session_transaction() as session:
        uid=session['user_id']
    with store.repo.transaction() as db:
        assert db.execute('SELECT role FROM users WHERE id=?',(uid,)).fetchone()[0]=='admin'
    assert store.card(bid,cid)['stamps']==1
    assert post(client,f'/admin/{other}/manage').status_code==303
    assert client.get('/business/scan?code='+cid).status_code==400
    assert 'Otro local' in client.get('/business/').get_data(as_text=True)
    client.get('/admin/')
    assert client.get('/business/').status_code==302
    business=app.test_client();login(business)
    assert post(business,f'/admin/{other}/manage').status_code==403


def test_normal_cycle_and_daily_limit_across_cycles(platform):
    _,store,bid=platform;p=store.program(bid);p['goal']=1;store.save_program(bid,p);store.publish(bid)
    cid,_=enroll(store,bid);aid=actor(store,bid)
    store.movement(bid,cid,'stamp',aid)
    with pytest.raises(PlatformError):store.next_cycle(bid,cid,aid,1)
    store.movement(bid,cid,'redeem',aid)
    store.next_cycle(bid,cid,aid,1)
    assert store.card(bid,cid)['cycle']==2 and store.card(bid,cid)['stamps']==0
    with pytest.raises(PlatformError):store.next_cycle(bid,cid,aid,1)
    with pytest.raises(PlatformError):store.movement(bid,cid,'stamp',aid)
    assert store.cycle_starts(bid,cid)[0]['test']==0
    assert store.totals(bid)=={'stamps':1,'rewards':1}


def test_deleted_google_pass_expires_and_new_registration_uses_new_id(setup,transport):
    store,sync,bid,cid,aid=setup;assert sync.sync(bid,cid)
    oid=store.card(bid,cid)['object_id'];assert store.delete_customer(bid,cid,aid)
    assert sync.revoke_pending(bid)==1
    assert transport.resources['loyaltyObject/'+oid]['state']=='EXPIRED'
    assert transport.resources['loyaltyObject/'+oid]['accountName']=='Tarjeta dada de baja'
    assert transport.resources['loyaltyObject/'+oid]['barcode']['value']!=''+cid
    new,_=store.enroll(bid,{'name':'Nuevo','phone':'123456789','consent':'yes'})
    assert sync.sync(bid,new)
    assert store.card(bid,new)['object_id']!=oid
    assert store.revocations(bid)[0]['status']=='done'


def test_revocation_outage_never_keeps_phone_reserved(setup,transport):
    store,sync,bid,cid,aid=setup;assert sync.sync(bid,cid)
    oid=store.card(bid,cid)['object_id'];store.delete_customer(bid,cid,aid)
    transport.fail=True
    assert sync.revoke_pending(bid)==0
    assert store.revocations(bid)[0]['status']=='pending'
    store.enroll(bid,{'name':'De nuevo','phone':'123456789','consent':'yes'})
    transport.fail=False
    assert sync.revoke_pending(bid)==1
    assert transport.resources['loyaltyObject/'+oid]['state']=='EXPIRED'


def test_delete_cleans_campaign_and_blocks_inflight_message(setup,transport):
    import time
    store,sync,bid,cid,aid=setup;sync.sync(bid,cid)
    with store.repo.transaction() as db:db.execute('UPDATE cards SET has_users=1,wallet_consent=1 WHERE id=?',(cid,))
    campaigns=WalletCampaigns(store);campaign=campaigns.prepare(bid,aid,[cid],'Hola','Te esperamos')
    with store.repo.transaction() as db:db.execute("UPDATE wallet_recipients SET status='sending',lease_until=? WHERE campaign_id=?",(int(time.time())+300,campaign))
    with pytest.raises(PlatformError):store.delete_customer(bid,cid,aid)
    with store.repo.transaction() as db:db.execute("UPDATE wallet_recipients SET status='queued',lease_until=0 WHERE campaign_id=?",(campaign,))
    store.delete_customer(bid,cid,aid)
    assert campaigns.history(bid)==[]


def test_publish_current_form_updates_color_fields_and_same_object(setup,transport):
    store,sync,bid,cid,aid=setup;sync.sync(bid,cid);store.movement(bid,cid,'stamp',aid)
    oid=store.card(bid,cid)['object_id'];app=create_app(store.config,database_path=store.repo.path);app.testing=True
    client=app.test_client();login(client)
    p=store.program(bid)
    data={k:p[k] for k in ('business','name','description','conditions','reward','goal','logo')}
    data.update(primary='#BADA49',intent='publish',visible_fields=['reward','remaining'],
                field_label=['Horario','',''],field_value=['De 9 a 18','',''])
    assert post(client,'/business/program',data).status_code==303
    current=store.card(bid,cid)
    assert current['object_id']==oid and current['stamps']==1 and current['wallet_state']=='ready'
    obj=transport.resources['loyaltyObject/'+oid];cl=transport.resources['loyaltyClass/'+obj['classId']]
    assert cl['hexBackgroundColor']=='#BADA49'
    assert cl['textModulesData']==[{'id':'custom_0','header':'Horario','body':'De 9 a 18'}]
    assert {m['id'] for m in obj['textModulesData']}=={'reward','remaining'}
    assert obj['heroImage'] is None and obj['imageModulesData']==[]


def test_download_simple_centered_logo_and_qr(platform):
    app,store,bid=platform;store.publish(bid);cid,_=enroll(store,bid);card=store.card(bid,cid)
    raw=render_card(store.program(bid,True),0,app.extensions['assets'],app.extensions['uploads'],card)
    image=Image.open(io.BytesIO(raw));assert image.size==(960,1280)
    assert image.getpixel((0,0))==(24,62,55)
    assert contrast_color('#BADA49')=='#000000' and contrast_color('#183E37')=='#FFFFFF'


def test_lan_business_requires_explicit_optin(tmp_path):
    config=Config({'SECRET_KEY':'test-lan'});config.lan_business=True
    app=create_app(config,lan_ip='192.168.1.20',database_path=tmp_path/'p.db');store=app.extensions['platform'];store.seed()
    client=app.test_client();args={'base_url':'http://192.168.1.20','environ_overrides':{'REMOTE_ADDR':'192.168.1.30'}}
    html=client.get('/login',**args).get_data(as_text=True)
    import re
    token=re.search('name="csrf" value="([^"]+)"',html).group(1)
    assert client.post('/login',data={'csrf':token,'email':'gol@reloyal.test','password':'GolDorado-Demo-2026!'},**args).status_code==303
    assert client.get('/business/scan',**args).status_code==200
    assert client.get('/admin/',**args).status_code==403


def test_admin_stale_tab_cannot_save_into_other_local(platform):
    from web.security import bound_csrf
    app,store,bid=platform;other=store.create_business('Otro','otro','tabs@example.test','Another-Demo-2026!')
    client=app.test_client();login(client,True);post(client,f'/admin/{bid}/manage')
    with client.session_transaction() as session:old_token=bound_csrf(session['csrf'],bid)
    post(client,f'/admin/{other}/manage')
    response=client.post('/business/program',data={'csrf':old_token,'business_context':bid,**store.program(bid)})
    assert response.status_code==400
    assert store.program(other)['business']=='Otro'
    assert post(client,'/logout').status_code==303


def test_delete_waits_for_existing_wallet_sync_lease(setup,transport):
    import time
    store,sync,bid,cid,aid=setup;sync.sync(bid,cid)
    with store.repo.transaction() as db:db.execute('UPDATE programs SET lease_until=? WHERE business_id=?',(int(time.time())+300,bid))
    store.delete_customer(bid,cid,aid)
    assert sync.revoke_pending(bid)==0 and store.revocations(bid)[0]['status']=='pending'
    with store.repo.transaction() as db:db.execute('UPDATE programs SET lease_until=0 WHERE business_id=?',(bid,))
    assert sync.revoke_pending(bid)==1


def test_custom_fields_validate_limits_and_calculated_progress_not_editable(platform):
    _,store,bid=platform;p=store.program(bid)
    p['custom_fields']=[{'label':'Campo','value':'Texto'}]*4
    with pytest.raises(PlatformError):store.save_program(bid,p)
    p['custom_fields']=[];p['visible_fields']=['stamps=999']
    with pytest.raises(PlatformError):store.save_program(bid,p)


def test_public_image_rejects_private_dns_before_connect(monkeypatch):
    from services.public_image import public_image
    monkeypatch.setattr('services.public_image.socket.getaddrinfo',lambda *a,**k:[(2,1,6,'',('127.0.0.1',443))])
    monkeypatch.setattr('services.public_image.urllib3.HTTPSConnectionPool',lambda *a,**k:pytest.fail('Private network must not be contacted'))
    assert public_image('https://example.test/logo.png') is None


def test_v2_migration_creates_backup_without_changing_accounts_or_cards(tmp_path):
    from repositories.migrations import migrate
    from tests.test_durable import legacy
    path=tmp_path/'v2.sqlite3';legacy(path,2)
    with sqlite3.connect(path) as db:
        before=db.execute('SELECT id,name,phone,stamps,goal,object_id,cycle FROM cards').fetchall()
        accounts=db.execute('SELECT id,email,password_hash,role,business_id FROM users').fetchall()
    backups=migrate(path)
    assert backups and 'pre-v3' in backups[0].name
    with sqlite3.connect(path) as db:
        assert db.execute('SELECT id,name,phone,stamps,goal,object_id,cycle FROM cards').fetchall()==before
        assert db.execute('SELECT id,email,password_hash,role,business_id FROM users').fetchall()==accounts
    with sqlite3.connect(backups[0]) as db:
        assert db.execute('PRAGMA user_version').fetchone()[0]==2
        assert db.execute('SELECT id FROM cards').fetchone()[0]=='c'


def test_external_return_cookie_policy_keeps_post_csrf(platform):
    app,_,_=platform;client=app.test_client()
    response=client.get('/login')
    assert 'SameSite=Lax' in response.headers['Set-Cookie']
    assert 'HttpOnly' in response.headers['Set-Cookie']
    assert client.post('/login',data={'email':'gol@reloyal.test','password':'GolDorado-Demo-2026!'}).status_code==400
