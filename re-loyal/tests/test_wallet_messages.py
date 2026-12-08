"""Mensajería real por contrato, sin consumir cuotas de Google durante tests."""
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import Mock

import pytest

from domain.program import PlatformError
from services.google_wallet import WalletError
from services.wallet_campaigns import WalletCampaigns
from tests.test_platform import actor, login, post
from tests.test_wallet_platform import setup, transport


def eligible_card(store,bid,cid):
    with store.repo.transaction() as db:
        db.execute('UPDATE cards SET wallet_consent=1,has_users=1 WHERE business_id=? AND id=?',(bid,cid))


def draft(setup,transport):
    store,sync,bid,cid,aid=setup
    assert sync.sync(bid,cid)
    eligible_card(store,bid,cid)
    oid=store.card(bid,cid)['object_id']
    transport.resources['loyaltyObject/'+oid]['hasUsers']=True
    campaigns=WalletCampaigns(store)
    campaign=campaigns.prepare(bid,aid,[cid],'Tu recompensa','¡Solo falta una visita!')
    return campaigns,campaign,oid


def test_segment_precise_remaining_and_rewards(setup,transport):
    store,_,bid,cid,aid=setup;campaigns=WalletCampaigns(store);store.config.test_tools=True
    assert campaigns.segment(bid,'eq','7')[0]['id']==cid
    store.movement(bid,cid,'stamp',aid,quantity=4,test=True)
    assert campaigns.segment(bid,'eq','3')[0]['id']==cid
    assert campaigns.segment(bid,'gt','2')[0]['id']==cid
    assert campaigns.segment(bid,'lt','4')[0]['id']==cid
    assert campaigns.segment(bid,'between','2',maximum='3')[0]['id']==cid
    assert campaigns.segment(bid,'eq','1')==[]
    store.movement(bid,cid,'stamp',aid,quantity=2,test=True)
    assert campaigns.segment(bid,'eq','1')[0]['id']==cid
    store.movement(bid,cid,'stamp',aid,test=True)
    assert campaigns.segment(bid,'eq','0')[0]['id']==cid
    store.movement(bid,cid,'redeem',aid)
    assert campaigns.segment(bid,'eq','0')==[]
    assert campaigns.segment(bid)[0]['id']==cid
    with pytest.raises(PlatformError):campaigns.segment(bid,'eq','-1')


def test_prepare_review_no_send_until_confirm_and_idempotent(setup,transport):
    campaigns,campaign,oid=draft(setup,transport);store,_,bid,cid,aid=setup
    assert not any(r.endswith('/addMessage') for _,r,_ in transport.calls)
    campaigns.confirm(bid,aid,campaign)
    campaigns.confirm(bid,aid,campaign)
    _,rows=campaigns.campaign(bid,campaign)
    assert rows[0]['status']=='accepted'
    calls=[body for m,r,body in transport.calls if r.endswith('/addMessage')]
    assert len(calls)==1 and calls[0]['message']['messageType']=='TEXT_AND_NOTIFY'
    assert all(r.startswith('loyaltyObject/') for m,r,body in transport.calls if r.endswith('/addMessage'))
    assert len(transport.resources['loyaltyObject/'+oid]['messages'])==1


def test_quota_three_per_24h(setup,transport):
    campaigns,campaign,_=draft(setup,transport);store,_,bid,cid,aid=setup
    campaigns.confirm(bid,aid,campaign)
    for i in range(3):
        new=campaigns.prepare(bid,aid,[cid],'Novedad',f'Mensaje {i}')
        campaigns.confirm(bid,aid,new)
    assert sum(r.endswith('/addMessage') for _,r,_ in transport.calls)==3
    _,rows=campaigns.campaign(bid,new)
    assert rows[0]['status']=='failed' and 'diario' in rows[0]['error']


def test_timeout_after_accept_reconciles_without_resend(setup,transport,monkeypatch):
    campaigns,campaign,oid=draft(setup,transport);store,_,bid,cid,aid=setup
    original=transport.request
    def uncertain(method,url,**kwargs):
        result=original(method,url,**kwargs)
        if url.endswith('/addMessage'):raise WalletError('Respuesta perdida')
        return result
    monkeypatch.setattr(transport,'request',uncertain)
    campaigns.confirm(bid,aid,campaign)
    _,rows=campaigns.campaign(bid,campaign)
    assert rows[0]['status']=='unknown'
    campaigns.confirm(bid,aid,campaign)
    campaigns.deliver(bid,campaign,rows[0]['id'],aid,reconcile=True)
    _,rows=campaigns.campaign(bid,campaign)
    assert rows[0]['status']=='accepted'
    assert sum(r.endswith('/addMessage') for _,r,_ in transport.calls)==1


def test_uncertain_absent_message_never_resends(setup,transport,monkeypatch):
    campaigns,campaign,_=draft(setup,transport);store,_,bid,cid,aid=setup
    original=campaigns.wallet.message
    monkeypatch.setattr(campaigns.wallet,'message',Mock(side_effect=WalletError('Tiempo agotado')))
    campaigns.confirm(bid,aid,campaign)
    _,rows=campaigns.campaign(bid,campaign)
    monkeypatch.setattr(campaigns.wallet,'message',original)
    campaigns.deliver(bid,campaign,rows[0]['id'],aid,reconcile=True)
    _,rows=campaigns.campaign(bid,campaign)
    assert rows[0]['status']=='unknown'
    assert not any(r.endswith('/addMessage') for _,r,_ in transport.calls)


def test_no_saved_pass_and_tenant_rejected(setup,transport):
    store,sync,bid,cid,aid=setup;sync.sync(bid,cid);campaigns=WalletCampaigns(store)
    with pytest.raises(PlatformError):campaigns.prepare(bid,aid,[cid],'Hola','Mensaje')
    eligible_card(store,bid,cid)
    other=store.create_business('Otro','otro','other@msg.test','Another-Demo-2026!')
    with pytest.raises(PlatformError):campaigns.prepare(other,actor(store,other),[cid],'Hola','Mensaje')
    with pytest.raises(PlatformError):campaigns.prepare(bid,actor(store,other),[cid],'Hola','Mensaje')


def test_google_uninstalled_is_not_accepted(setup,transport):
    campaigns,campaign,oid=draft(setup,transport);store,_,bid,cid,aid=setup
    transport.resources['loyaltyObject/'+oid]['hasUsers']=False
    campaigns.confirm(bid,aid,campaign)
    _,rows=campaigns.campaign(bid,campaign)
    assert rows[0]['status']=='failed'
    assert not any(r.endswith('/addMessage') for _,r,_ in transport.calls)


def test_card_pending_sync_does_not_block_saved_pass_delivery(setup,transport):
    campaigns,campaign,_=draft(setup,transport);store,_,bid,cid,aid=setup
    c=store.card(bid,cid);store.update_customer(bid,cid,{'name':c['name'],'phone':c['phone']})
    campaigns.confirm(bid,aid,campaign)
    assert campaigns.campaign(bid,campaign)[1][0]['status']=='accepted'
    assert sum(r.endswith('/addMessage') for _,r,_ in transport.calls)==1


def test_demo_never_sends_and_rejects_markup(setup,transport):
    campaigns,campaign,_=draft(setup,transport);store,_,bid,cid,aid=setup
    with pytest.raises(PlatformError):campaigns.prepare(bid,aid,[cid],'Hola','<script>bad</script>')
    store.config.mode='demo'
    with pytest.raises(PlatformError):campaigns.confirm(bid,aid,campaign)
    with pytest.raises(PlatformError):campaigns.prepare(bid,aid,[cid],'Hola','Mensaje')
    assert not any(r.endswith('/addMessage') for _,r,_ in transport.calls)


def test_ten_message_cap_is_not_silently_pruned(setup,transport):
    campaigns,campaign,oid=draft(setup,transport);store,_,bid,cid,aid=setup
    transport.resources['loyaltyObject/'+oid]['messages']=[{'id':str(i),'body':'Anterior'} for i in range(10)]
    campaigns.confirm(bid,aid,campaign)
    assert campaigns.campaign(bid,campaign)[1][0]['status']=='failed'
    assert len(transport.resources['loyaltyObject/'+oid]['messages'])==10


def test_concurrent_confirmation_never_double_posts(setup,transport):
    campaigns,campaign,_=draft(setup,transport);store,_,bid,cid,aid=setup
    with ThreadPoolExecutor(max_workers=2) as pool:
        list(pool.map(lambda _:campaigns.confirm(bid,aid,campaign),range(2)))
    assert sum(r.endswith('/addMessage') for _,r,_ in transport.calls)==1


def test_http_review_confirm_and_csrf(setup,transport):
    from app import create_app
    campaigns,campaign,_=draft(setup,transport);store,_,bid,cid,aid=setup
    app=create_app(store.config,database_path=store.repo.path);app.testing=True
    client=app.test_client();assert login(client).status_code==303
    import re
    page=client.get('/business/customers?comparison=gt&amount=0')
    assert page.status_code==200
    token=re.search(r'name="selection_token" value="([^"]+)"',page.get_data(as_text=True))[1]
    response=post(client,'/business/customers/messages/review',{'selection_token':token,'cards':[cid],'header':'Tu próximo sello','body':'¡Te esperamos pronto!'})
    assert response.status_code==303
    location=response.headers['Location'];campaign_id=location.rsplit('/',1)[1]
    html=client.get(location).get_data(as_text=True)
    assert '1 destinatario' in html and '¡Te esperamos pronto!' in html
    assert client.post(location+'/send',data={'confirm':'yes','csrf':'invalid'}).status_code==400
    assert post(client,location+'/send').status_code==400
    assert not any(r.endswith('/addMessage') for _,r,_ in transport.calls)
    assert post(client,location+'/send',{'confirm':'yes'}).status_code==303
    html=client.get(location).get_data(as_text=True)
    assert 'Aceptado por Google' in html
    assert post(client,location+'/send',{'confirm':'yes'}).status_code==303
    assert sum(r.endswith('/addMessage') for _,r,_ in transport.calls)==1


def test_stamping_preserves_existing_messages(setup,transport):
    campaigns,campaign,oid=draft(setup,transport);store,sync,bid,cid,aid=setup
    campaigns.confirm(bid,aid,campaign)
    previous=list(transport.resources['loyaltyObject/'+oid]['messages'])
    store.movement(bid,cid,'stamp',aid)
    assert sync.sync(bid,cid)
    assert transport.resources['loyaltyObject/'+oid]['messages']==previous


def test_unknown_result_can_be_reconciled_when_card_pending_sync(setup,transport,monkeypatch):
    campaigns,campaign,oid=draft(setup,transport);store,_,bid,cid,aid=setup
    original=transport.request
    def uncertain(method,url,**kwargs):
        result=original(method,url,**kwargs)
        if url.endswith('/addMessage'):raise WalletError('Respuesta perdida')
        return result
    monkeypatch.setattr(transport,'request',uncertain)
    campaigns.confirm(bid,aid,campaign)
    row=campaigns.campaign(bid,campaign)[1][0]
    assert row['status']=='unknown'
    card=store.card(bid,cid)
    store.update_customer(bid,cid,{'name':card['name'],'phone':card['phone']})
    campaigns.deliver(bid,campaign,row['id'],aid,reconcile=True)
    assert campaigns.campaign(bid,campaign)[1][0]['status']=='accepted'
    assert sum(r.endswith('/addMessage') for _,r,_ in transport.calls)==1


def test_old_uncertainty_does_not_permanently_block_new_campaigns(setup,transport,monkeypatch):
    import time
    campaigns,campaign,_=draft(setup,transport);store,_,bid,cid,aid=setup
    original=campaigns.wallet.message
    monkeypatch.setattr(campaigns.wallet,'message',Mock(side_effect=WalletError('Tiempo agotado')))
    campaigns.confirm(bid,aid,campaign)
    with store.repo.transaction() as db:
        db.execute('UPDATE wallet_recipients SET attempted_at=? WHERE campaign_id=?',(int(time.time())-86401,campaign))
    monkeypatch.setattr(campaigns.wallet,'message',original)
    new=campaigns.prepare(bid,aid,[cid],'Otra novedad','Un mensaje diferente revisado otro día')
    campaigns.confirm(bid,aid,new)
    assert campaigns.campaign(bid,new)[1][0]['status']=='accepted'
    campaigns.confirm(bid,aid,campaign)  # El original incierto nunca se reenvía.
    assert sum(r.endswith('/addMessage') for _,r,_ in transport.calls)==1


@pytest.mark.parametrize('comparison,amount,maximum',[
    ('eq','8',''),('gt','-1',''),('lt','1.5',''),('eq','abc',''),
    ('between','4','2'),('between','2',''),('between','','2'),('near','1',''),('eq','+1','')])
def test_remaining_rejects_invalid_values(setup,comparison,amount,maximum):
    store,_,bid,_,_=setup
    with pytest.raises(PlatformError):
        WalletCampaigns(store).criteria(bid,comparison,amount,maximum)


def token_from(client,path='/business/customers'):
    import re
    page=client.get(path)
    assert page.status_code==200
    return re.search(r'name="selection_token" value="([^"]+)"',page.get_data(as_text=True))[1]


def test_all_pages_selection_full_send_exclusion_and_review_replay(setup,transport):
    from app import create_app
    store,sync,bid,cid,aid=setup
    ids=[cid]
    for i in range(55):
        new,_=store.enroll(bid,{'name':f'Cliente {i}','phone':f'54911000{i:04}','consent':'yes'})
        ids.append(new)
    for identity in ids:
        assert sync.sync(bid,identity)
        eligible_card(store,bid,identity)
        transport.resources['loyaltyObject/'+store.card(bid,identity)['object_id']]['hasUsers']=True
    app=create_app(store.config,database_path=store.repo.path);app.testing=True
    client=app.test_client();login(client)
    page=client.get('/business/customers').get_data(as_text=True)
    assert page.count('data-recipient value=')==25
    assert 'todas las páginas' in page and 'Página 1 de 3' in page
    token=token_from(client,'/business/customers?comparison=eq&amount=7&page=2')
    data={'selection_token':token,'selection_mode':'all','excluded':[cid],
          'header':'Novedad','body':'Te esperamos en tu próxima visita.'}
    response=post(client,'/business/customers/messages/review',data)
    assert response.status_code==303
    assert post(client,'/business/customers/messages/review',data).headers['Location']==response.headers['Location']
    path=response.headers['Location'];campaign=path.rsplit('/',1)[1]
    campaigns=WalletCampaigns(store)
    assert len(campaigns.campaign(bid,campaign)[1])==55
    assert post(client,path+'/send',{'confirm':'yes'}).status_code==303
    assert post(client,path+'/send',{'confirm':'yes'}).status_code==303
    messages=[r for _,r,_ in transport.calls if r.endswith('/addMessage')]
    assert len(messages)==55 and len(set(messages))==55
    assert 'loyaltyObject/'+store.card(bid,cid)['object_id']+'/addMessage' not in messages
    status=client.get(path+'/status').get_json()
    assert status['counts']['accepted']==55 and not status['pending']


def test_signed_selection_rejects_stale_tampered_and_out_of_filter(setup,transport):
    from app import create_app
    campaigns,_,_=draft(setup,transport);store,_,bid,cid,aid=setup
    app=create_app(store.config,database_path=store.repo.path);app.testing=True
    client=app.test_client();login(client)
    token=token_from(client,'/business/customers?comparison=eq&amount=0')
    data={'selection_token':token,'cards':[cid],'header':'Hola','body':'Te esperamos.'}
    assert post(client,'/business/customers/messages/review',data).status_code==400
    data['selection_token']=token+'invalid'
    assert post(client,'/business/customers/messages/review',data).status_code==400
    data['selection_token']=token_from(client)
    with store.repo.transaction() as db:
        db.execute('UPDATE cards SET has_users=0 WHERE id=?',(cid,))
    assert post(client,'/business/customers/messages/review',data).status_code==400
    assert not any(r.endswith('/addMessage') for _,r,_ in transport.calls)


def test_comparators_strict_boundaries_and_dynamic_published_goal(setup):
    store,_,bid,cid,aid=setup;campaigns=WalletCampaigns(store)
    assert campaigns.segment(bid,'gt','7')==[]
    assert campaigns.segment(bid,'lt','7')==[]
    assert campaigns.segment(bid,'lt','0')==[]
    assert len(campaigns.segment(bid,'between','7',maximum='7'))==1
    # Un borrador diferente no cambia el objetivo del programa publicado.
    import json
    with store.repo.transaction() as db:
        row=db.execute('SELECT draft FROM programs WHERE business_id=?',(bid,)).fetchone()
        p=json.loads(row[0]);p['goal']=12
        db.execute('UPDATE programs SET draft=? WHERE business_id=?',(json.dumps(p),bid))
    assert campaigns.criteria(bid)['goal']==7
    with pytest.raises(PlatformError):campaigns.segment(bid,'eq','12')


def test_aggregate_results_are_truthful():
    assert WalletCampaigns.summary([{'status':'accepted'},{'status':'failed'}])['label']=='Envío parcial'
    assert WalletCampaigns.summary([{'status':'failed'}])['label']=='Envío fallido'
    assert WalletCampaigns.summary([{'status':'unknown'}])['label']=='Resultado incierto'


def test_explicit_selection_deduplicates_and_requires_message(setup,transport):
    from app import create_app
    campaigns,_,_=draft(setup,transport);store,_,bid,cid,aid=setup
    app=create_app(store.config,database_path=store.repo.path);app.testing=True
    client=app.test_client();login(client)
    token=token_from(client)
    data={'selection_token':token,'cards':[cid,cid],'header':'Hola','body':'Tu recompensa te espera.'}
    path='/business/customers/messages/review'
    assert post(client,path,{**data,'cards':[]}).status_code==400
    assert post(client,path,{**data,'body':'   '}).status_code==400
    assert post(client,path,{**data,'header':''}).status_code==400
    response=post(client,path,data)
    assert response.status_code==303
    identity=response.headers['Location'].rsplit('/',1)[1]
    assert len(campaigns.campaign(bid,identity)[1])==1


def test_token_cannot_be_reused_in_another_business(setup,transport):
    from app import create_app
    campaigns,_,_=draft(setup,transport);store,_,bid,cid,aid=setup
    other=store.create_business('Otro','otro','other@selection.test','Another-Demo-2026!')
    store.publish(other)
    app=create_app(store.config,database_path=store.repo.path);app.testing=True
    client=app.test_client();login(client)
    token=token_from(client)
    post(client,'/logout')
    assert post(client,'/login',{'email':'other@selection.test','password':'Another-Demo-2026!'}).status_code==303
    response=post(client,'/business/customers/messages/review',{'selection_token':token,'cards':[cid],'header':'Hola','body':'Mensaje'})
    assert response.status_code==400


def test_client_without_wallet_requirements_can_be_selected_and_reviewed_but_not_sent(setup,transport):
    import re
    from app import create_app
    store,_,bid,cid,aid=setup
    app=create_app(store.config,database_path=store.repo.path);app.testing=True
    client=app.test_client();login(client)
    html=client.get('/business/customers').get_data(as_text=True)
    checkbox=re.search(r'<input[^>]*data-recipient[^>]*>',html)[0]
    assert 'disabled' not in checkbox and 'data-eligible="no"' in checkbox
    assert 'data-selection-readiness' in html
    token=token_from(client)
    response=post(client,'/business/customers/messages/review',{
        'selection_token':token,'cards':[cid],'header':'Hola','body':'Mensaje'})
    assert response.status_code==200
    assert 'Vista previa: no se ha enviado ningún mensaje.' in response.get_data(as_text=True)
    assert 'Google no ha confirmado el pase guardado' in response.get_data(as_text=True)
    with store.repo.transaction() as db:
        assert db.execute('SELECT COUNT(*) FROM wallet_campaigns').fetchone()[0]==0
    assert not any(r.endswith('/addMessage') for _,r,_ in transport.calls)
    assert not store.card(bid,cid)['wallet_consent']


def test_demo_allows_real_data_preview_without_creating_or_sending_campaign(setup,transport):
    from app import create_app
    campaigns,_,_=draft(setup,transport);store,_,bid,cid,aid=setup
    store.config.mode='demo'
    app=create_app(store.config,database_path=store.repo.path);app.testing=True
    client=app.test_client();login(client)
    token=token_from(client)
    response=post(client,'/business/customers/messages/review',{
        'selection_token':token,'cards':[cid],'header':'Prueba de revisión','body':'Este es mi mensaje.'})
    assert response.status_code==200
    html=response.get_data(as_text=True)
    assert 'Prueba de revisión' in html and 'Este es mi mensaje.' in html and 'Alex' in html
    assert 'modo DEMO' in html and 'Vista previa: no se ha enviado ningún mensaje.' in html
    assert '/send' not in html
    assert not any(r.endswith('/addMessage') for _,r,_ in transport.calls)


def test_mixed_preview_never_silently_sends_only_eligible_subset(setup,transport):
    from app import create_app
    campaigns,_,_=draft(setup,transport);store,_,bid,cid,aid=setup
    other,_=store.enroll(bid,{'name':'Cliente sin requisitos','phone':'549110007777','consent':'yes'})
    app=create_app(store.config,database_path=store.repo.path);app.testing=True
    client=app.test_client();login(client)
    token=token_from(client)
    response=post(client,'/business/customers/messages/review',{
        'selection_token':token,'selection_mode':'all','cards':[other],
        'header':'Revisión mixta','body':'Este es el mensaje.'})
    assert response.status_code==200
    html=response.get_data(as_text=True)
    assert '2 destinatarios seleccionados' in html and 'Alex' in html and 'Cliente sin requisitos' in html
    assert 'No se enviará silenciosamente' in html
    assert not any(r.endswith('/addMessage') for _,r,_ in transport.calls)


@pytest.mark.parametrize('legacy_flag',[0,1])
@pytest.mark.parametrize('wallet_state',['ready','pending','disabled'])
def test_saved_pass_receives_messages_independent_of_legacy_permission_and_sync(setup,transport,legacy_flag,wallet_state):
    store,sync,bid,cid,aid=setup
    assert sync.sync(bid,cid)
    with store.repo.transaction() as db:
        db.execute('UPDATE cards SET has_users=1,wallet_consent=?,wallet_state=? WHERE id=?',(legacy_flag,wallet_state,cid))
    oid=store.card(bid,cid)['object_id']
    transport.resources['loyaltyObject/'+oid]['hasUsers']=True
    campaigns=WalletCampaigns(store)
    assert campaigns.eligible(store.card(bid,cid))
    assert campaigns.blockers(store.card(bid,cid))==[]
    campaign=campaigns.prepare(bid,aid,[cid],'Hola','Mensaje a tu pase guardado.')
    campaigns.confirm(bid,aid,campaign)
    assert campaigns.campaign(bid,campaign)[1][0]['status']=='accepted'
    assert sum(r.endswith('/addMessage') for _,r,_ in transport.calls)==1
    assert store.card(bid,cid)['wallet_consent']==legacy_flag


def test_wallet_saved_filter_combines_with_remaining_and_rejects_unknown_values(setup,transport):
    store,sync,bid,cid,aid=setup;assert sync.sync(bid,cid)
    other,_=store.enroll(bid,{'name':'Sin Wallet','phone':'549110001234','consent':'yes'})
    with store.repo.transaction() as db:
        db.execute('UPDATE cards SET has_users=1,wallet_consent=0,stamps=4 WHERE id=?',(cid,))
    campaigns=WalletCampaigns(store)
    assert {c['id'] for c in campaigns.segment(bid,wallet='all')}=={cid,other}
    assert [c['id'] for c in campaigns.segment(bid,wallet='saved')]==[cid]
    assert [c['id'] for c in campaigns.segment(bid,wallet='not_saved')]==[other]
    assert [c['id'] for c in campaigns.segment(bid,'eq','3',wallet='saved')]==[cid]
    assert campaigns.segment(bid,'eq','3',wallet='not_saved')==[]
    assert [c['id'] for c in campaigns.segment(bid,'between','2',maximum='4',wallet='saved')]==[cid]
    with pytest.raises(PlatformError):campaigns.criteria(bid,wallet='invalid')


def test_wallet_filter_http_selection_and_profile_no_longer_ask_permission(setup,transport):
    from app import create_app
    campaigns,_,_=draft(setup,transport);store,_,bid,cid,aid=setup
    other,_=store.enroll(bid,{'name':'Sin Wallet','phone':'549110009876','consent':'yes'})
    with store.repo.transaction() as db:
        db.execute('UPDATE cards SET wallet_consent=0 WHERE id=?',(cid,))
    app=create_app(store.config,database_path=store.repo.path);app.testing=True
    client=app.test_client();login(client)
    html=client.get('/business/customers?wallet=saved').get_data(as_text=True)
    assert 'name="wallet"' in html and 'Pase guardado' in html
    assert 'value="'+cid+'" data-eligible="yes"' in html
    assert 'value="'+other+'" data-eligible' not in html
    token=token_from(client,'/business/customers?wallet=saved')
    assert post(client,'/business/customers/messages/review',{'selection_token':token,'cards':[other],
               'header':'Hola','body':'Mensaje'}).status_code==400
    response=post(client,'/business/customers/messages/review',{'selection_token':token,'selection_mode':'all',
               'header':'Hola','body':'Mensaje'})
    assert response.status_code==303
    assert len(campaigns.campaign(bid,response.headers['Location'].rsplit('/',1)[1])[1])==1
    token=token_from(client,'/business/customers?wallet=not_saved')
    response=post(client,'/business/customers/messages/review',{'selection_token':token,'cards':[other],
               'header':'Hola','body':'Mensaje'})
    assert response.status_code==200 and 'Google no ha confirmado' in response.get_data(as_text=True)
    assert 'name="wallet_consent"' not in client.get('/p/gol-dorado').get_data(as_text=True)
    assert client.get('/business/customers?wallet=invalid').status_code==400


def test_editing_profile_never_revokes_wallet_campaign_due_to_legacy_permission(setup,transport):
    campaigns,campaign,oid=draft(setup,transport);store,sync,bid,cid,aid=setup
    with store.repo.transaction() as db:
        db.execute('UPDATE cards SET wallet_consent=0 WHERE id=?',(cid,))
    card=store.card(bid,cid)
    store.update_customer(bid,cid,{'name':card['name'],'phone':card['phone']})
    assert campaigns.campaign(bid,campaign)[1][0]['status']=='draft'
    assert not store.card(bid,cid)['wallet_consent']
    # Ni el permiso histórico ni la sincronización pendiente bloquean el mensaje.
    assert store.card(bid,cid)['wallet_state']=='pending'
    campaigns.confirm(bid,aid,campaign)
    assert campaigns.campaign(bid,campaign)[1][0]['status']=='accepted'
