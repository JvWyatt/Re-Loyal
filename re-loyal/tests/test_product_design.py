"""Contrato de diseño, mensajes y PWA. Solo DB/credenciales ficticias y transporte inyectado."""
import io
import json
import sqlite3
from unittest.mock import Mock

import pytest
from PIL import Image

from domain.program import PlatformError, validate_program
from repositories.migrations import migrate
from services.wallet_design import balances, class_payload, object_payload, preview
from tests.test_platform import platform, enroll, login, post, csrf
from tests.test_wallet_platform import setup, transport


@pytest.mark.parametrize('stamps,redeemed,remaining,rewards', [(0,0,7,0),(3,0,4,0),(7,0,0,1),(7,1,0,0)])
def test_native_balance_is_representation_only(stamps,redeemed,remaining,rewards):
    card={'id':'opaque-id','name':'Ficticio','goal':7,'stamps':stamps,'redeemed':redeemed}
    before=card.copy()
    program={'business':'Negocio','name':'Club','primary':'#123456','logo':'/media/logo.png','reward':'Premio','description':'Visita','conditions':'Una visita diaria'}
    model=preview(program,card);body=object_payload(program,card,'123.class','123.object')
    assert card==before
    assert balances(card)=={'remaining':remaining,'rewards':rewards}
    assert model['remaining']==remaining
    assert body['loyaltyPoints']=={'label':'Sellos','balance':{'string':f'{stamps}/7','int':None}}
    assert model['progress']==f'{stamps}/7' and model['progress_label']=='Sellos'
    assert body['secondaryLoyaltyPoints'] is None and model['rewards']==rewards
    assert body['barcode']['value']=='opaque-id' and 'notifyPreference' not in body


def test_program_preview_uses_same_mapper_without_save_or_jobs(platform):
    app,store,bid=platform;client=app.test_client();login(client)
    old=store.program(bid)
    data={**old,'name':'Nuevo club','reward':'Café gratis','primary':'#123456','hero':'','front_layout':'holder_first','visible_fields':['reward'],'field_label':['Horario'],'field_value':['9 a 18']}
    response=post(client,'/business/program/preview',data)
    assert response.status_code==200
    html=response.get_data(as_text=True)
    # Los detalles son de Wallet: el mismo mapper los produce, pero la tarjeta web no los repite.
    assert '<strong>Café gratis</strong>' in html and '#123456' in html and '9 a 18' not in html and 'wallet-details' not in html
    from services.wallet_design import preview as mapper
    assert any(d['body']=='9 a 18' for d in mapper({**old,'custom_fields':[{'label':'Horario','value':'9 a 18','type':'text'}],'visible_fields':['reward']}) ['details'])
    assert 'Premios · automático' not in html and 'Titular · ejemplo' not in html
    assert store.program(bid)==old
    with store.repo.read() as db:assert db.execute('SELECT COUNT(*) FROM wallet_jobs').fetchone()[0]==0
    assert client.post('/business/program/preview',data=data).status_code==400


def test_image_upload_crop_ownership_and_no_manual_urls(platform):
    app,store,bid=platform;client=app.test_client();login(client)
    image=io.BytesIO();Image.new('RGB',(500,700),'red').save(image,'PNG')
    token=csrf(client)
    response=client.post('/business/upload',data={'csrf':token,'purpose':'stamp_icon','image':(io.BytesIO(image.getvalue()),'photo.png')},headers={'Accept':'application/json'})
    assert response.status_code==200
    uri=response.get_json()['url']
    public=app.test_client().get(uri)
    # Se reduce sin deformar (500×700 conserva su proporción).
    assert Image.open(io.BytesIO(public.data)).size==(366,512)
    program=store.program(bid);store.save_program(bid,{**program,'stamp_icon':uri})
    other=store.create_business('Otro','otro','otro@example.test','Other-Account-2026!')
    with pytest.raises(PlatformError,match='no pertenece'):
        store.save_program(other,{**store.program(other),'stamp_icon':uri})
    html=client.get('/business/program').get_data(as_text=True)
    assert 'type="hidden" name="logo"' in html and 'data-stamp-upload="stamp_icon"' in html
    assert client.post('/business/upload',data={'csrf':token,'purpose':'hero','image':(io.BytesIO(image.getvalue()),'p.png')}).status_code==400
    assert 'placeholder="URL' not in html


def test_public_base_hosts_uploads_without_separate_asset_url(setup,transport):
    store,sync,bid,cid,aid=setup
    store.config.public_base='https://loyalty.example.test'
    assert sync.public_image('/media/'+'a'*32+'.png')=='https://loyalty.example.test/media/'+'a'*32+'.png'
    program=store.program(bid);program.update(hero='https://images.example.test/hero.png',front_layout='holder_first')
    store.save_program(bid,program);store.publish(bid)
    assert sync.sync(bid,cid)
    card=store.card(bid,cid)
    remote=transport.resources['loyaltyClass/'+store.revocations(bid)[0]['class_id']] if store.revocations(bid) else next(v for k,v in transport.resources.items() if k.startswith('loyaltyClass/'))
    expected=class_payload(store.program(bid,True),remote['id'],program['logo'])
    assert remote['classTemplateInfo']==expected['classTemplateInfo']
    # La imagen promocional se retiró: la zona de imagen es siempre el progreso de cada tarjeta.
    assert remote['heroImage'] is None and store.program(bid,True)['hero']==''
    assert card['stamps']==0 and card['goal']==7










def test_pwa_has_only_public_offline_cache_and_original_icons(platform):
    app,_,_=platform;client=app.test_client()
    manifest=client.get('/manifest.webmanifest')
    assert manifest.mimetype=='application/manifest+json'
    assert manifest.get_json()['display']=='standalone'
    for size in (192,512):assert Image.open(io.BytesIO(client.get(f'/app-icon/{size}.png').data)).size==(size,size)
    assert client.get('/manifest.webmanifest?start=https://evil.example').status_code==400
    assert client.get('/manifest.webmanifest?start=/p/local/card').get_json()['start_url']=='/p/local/card'
    worker=client.get('/service-worker.js').get_data(as_text=True)
    assert "event.request.method!=='GET'" in worker and 'fetch(event.request).catch' in worker
    assert 'cache.put' not in worker and "cache.addAll(['/offline.html'" in worker
    assert 'No se ha guardado ninguna operación' in client.get('/offline.html').get_data(as_text=True)
    javascript=client.get('/static/js/platform.js').get_data(as_text=True)
    assert "dataset.environment==='production'" in javascript
    assert 'registration.unregister()' in javascript


def test_v4_to_v5_keeps_old_campaign_semantics_and_data(tmp_path):
    from tests.test_durable import legacy
    path=tmp_path/'old.sqlite3';legacy(path,4)
    with sqlite3.connect(path) as db:
        db.execute("INSERT INTO wallet_campaigns VALUES('campaign','b','u','Título','Contenido','old',NULL)")
        before=db.execute('SELECT id,name,phone,stamps,goal,object_id,cycle FROM cards').fetchall()
    backups=migrate(path)
    assert [b.name.split('.pre-')[1].split('.sqlite3')[0] for b in backups]==['v5','v6','v7','v8','v9','v10','v11']
    with sqlite3.connect(path) as db:
        assert db.execute('SELECT id,name,phone,stamps,goal,object_id,cycle FROM cards').fetchall()==before
        assert db.execute('SELECT message_type FROM wallet_campaigns').fetchone()[0]=='TEXT_AND_NOTIFY'
        assert db.execute('SELECT COUNT(*) FROM wallet_jobs').fetchone()[0]==0


def test_explicit_asset_origin_can_serve_public_images(platform):
    from app import create_app
    app,store,bid=platform
    store.config.asset_base='https://images.example.test'
    app=create_app(store.config,database_path=store.repo.path)
    client=app.test_client()
    assert client.get('/assets/gol_dorado_logo.png',base_url='https://images.example.test').status_code==200
    assert client.get('/assets/gol_dorado_logo.png',base_url='https://not-configured.example.test').status_code==400
