"""Contrato REST del recorrido automático: clases propias y PATCH de objetos."""
import copy
from contextlib import contextmanager

import pytest

from domain.program import PlatformError
from services.google_wallet import GoogleWallet, WalletError
from services.platform_service import PlatformService
from services.wallet_sync import WalletSync


class Transport:
    def __init__(self):
        self.resources = {}
        self.calls = []
        self.approved = True
        self.fail = False

    def request(self, method, url, **options):
        resource = url.split('/v1/')[1]
        body = copy.deepcopy(options.get('json', {}))
        self.calls.append((method, resource, body))
        assert options['timeout'] == 20
        status = 200
        if self.fail:
            status = 503
            data = {}
        elif method == 'GET':
            status = 200 if resource in self.resources else 404
            data = copy.deepcopy(self.resources.get(resource, {}))
        elif method == 'POST':
            if resource.endswith('/addMessage'):
                key = resource.rsplit('/',1)[0]
                self.resources[key].setdefault('messages',[]).append(copy.deepcopy(body['message']))
                data = {'resource': copy.deepcopy(self.resources[key])}
                class Response:
                    status_code = 200
                    def json(self): return copy.deepcopy(data)
                return Response()
            key = resource + '/' + body['id']
            status = 409 if key in self.resources else 200
            data = body
            if resource == 'loyaltyClass':
                data['reviewStatus'] = 'approved' if self.approved else 'underReview'
            else:
                assert 'notifyPreference' not in body
                data['state'] = 'active'
                data['barcode']['type'] = 'qrCode'
                data['hasUsers'] = False
            self.resources[key] = copy.deepcopy(data)
        elif method == 'PATCH':
            if resource.startswith('loyaltyObject/') and body.get('state') != 'EXPIRED':
                assert 'notifyPreference' not in body  # Actualizaciones y limpieza silenciosas.
            self.resources[resource].update(body)
            data = copy.deepcopy(self.resources[resource])
            if resource.startswith('loyaltyClass/'):
                data['reviewStatus'] = 'approved' if self.approved else 'underReview'
                self.resources[resource] = copy.deepcopy(data)
        else:
            raise AssertionError(method)
        class Response:
            status_code = status
            def json(self):
                return copy.deepcopy(data)
        return Response()


@pytest.fixture
def transport(monkeypatch):
    fake = Transport()
    @contextmanager
    def session(self, credentials):
        yield fake
    monkeypatch.setattr(GoogleWallet, 'authorized_session', session)
    return fake


@pytest.fixture
def setup(tmp_path, real_config):
    store = PlatformService(tmp_path / 'p.db', real_config)
    store.seed()
    bid = store.business(slug='gol-dorado')['id']
    store.publish(bid)
    cid, _ = store.enroll(bid, {'name':'Alex','phone':'123456789','consent':'yes', 'birth_date': '1990-05-17'})
    with store.repo.transaction() as db:
        actor = db.execute('SELECT id FROM users WHERE business_id=?',(bid,)).fetchone()[0]
    return store, WalletSync(store), bid, cid, actor


def test_create_stamp_patch_and_has_users(setup, transport):
    store, sync, bid, cid, actor = setup
    assert sync.sync(bid, cid)
    before = store.card(bid,cid)
    oid = before['object_id']
    assert not before['has_users']
    store.movement(bid,cid,'stamp',actor)
    transport.resources['loyaltyObject/'+oid]['hasUsers'] = True
    assert sync.sync(bid,cid)
    after = store.card(bid,cid)
    assert after['object_id']==oid and after['has_users'] and after['wallet_state']=='ready'
    assert transport.resources['loyaltyObject/'+oid]['loyaltyPoints']['balance']=={'string':'1/7','int':None}
    assert transport.resources['loyaltyObject/'+oid]['secondaryLoyaltyPoints'] is None
    assert sum(method=='POST' and resource=='loyaltyObject' for method,resource,_ in transport.calls)==1
    assert sum(method=='PATCH' and resource.startswith('loyaltyObject/') for method,resource,_ in transport.calls)==1
    assert after['wallet_version']==after['version']


def test_400_enum_regression(setup, transport):
    _,sync,bid,cid,_=setup
    assert sync.sync(bid,cid)
    assert sync.sync(bid,cid)
    patch=[body for method,resource,body in transport.calls if method=='PATCH' and resource.startswith('loyaltyObject/')][0]
    assert 'notifyPreference' not in patch


def test_global_program_patch_preserves_object(setup,transport):
    store,sync,bid,cid,actor=setup
    assert sync.sync(bid,cid)
    oid=store.card(bid,cid)['object_id']
    store.movement(bid,cid,'stamp',actor)
    p=store.program(bid);p['reward']='Café gratis';store.save_program(bid,p);store.publish(bid)
    assert sync.sync(bid,cid)
    assert store.card(bid,cid)['object_id']==oid
    assert transport.resources['loyaltyObject/'+oid]['loyaltyPoints']['balance']['string']=='1/7'
    class_id=transport.resources['loyaltyObject/'+oid]['classId']
    assert transport.resources['loyaltyClass/'+class_id]['programName']=='Café gratis'
    assert sum(m=='POST' and r=='loyaltyClass' for m,r,_ in transport.calls)==1


def test_outage_does_not_rollback_movement(setup,transport):
    store,sync,bid,cid,actor=setup
    assert sync.sync(bid,cid)
    store.movement(bid,cid,'stamp',actor);transport.fail=True
    assert not sync.sync(bid,cid)
    assert store.card(bid,cid)['stamps']==1 and store.card(bid,cid)['wallet_state']=='pending'
    transport.fail=False
    assert sync.sync(bid,cid)


def test_class_pending_blocks_object(setup,transport):
    store,sync,bid,cid,_=setup
    transport.approved=False
    assert not sync.sync(bid,cid)
    assert not any(r=='loyaltyObject' for _,r,_ in transport.calls)
    assert store.card(bid,cid)['wallet_state']=='pending'


def test_conflicting_object_identity_never_patched(setup,transport):
    store,sync,bid,cid,_=setup
    assert sync.sync(bid,cid)
    oid=store.card(bid,cid)['object_id']
    transport.resources['loyaltyObject/'+oid]['barcode']['value']='attacker'
    count=len(transport.calls)
    assert not sync.sync(bid,cid)
    assert all(method=='GET' for method,_,_ in transport.calls[count:])


def test_simple_design_removes_banner_and_keeps_recovery_link(setup,transport):
    store,sync,bid,cid,_=setup
    store.config.asset_base='https://assets.example.test'
    store.config.public_base='http://192.168.1.20:5000'
    assert sync.sync(bid,cid)
    oid=store.card(bid,cid)['object_id']
    body=transport.resources['loyaltyObject/'+oid]
    # La cartilla usa el dominio público de recursos aunque la URL de la tarjeta sea local.
    assert body['heroImage']['sourceUri']['uri'].startswith('https://assets.example.test/art/terms/')
    assert not body.get('linksModuleData')   # los detalles quedan para los mensajes: sin enlaces


def test_card_id_only_appears_under_the_qr(setup,transport):
    store,sync,bid,cid,_=setup
    assert sync.sync(bid,cid)
    card=store.card(bid,cid)
    body=transport.resources['loyaltyObject/'+card['object_id']]
    # El texto bajo el QR es exactamente lo codificado (para escribirlo a mano); no es un campo aparte.
    assert body['barcode']['value']==cid and body['accountId']==cid
    assert body['barcode']['alternateText']==body['barcode']['value']==cid
    rows=transport.resources['loyaltyClass/'+card['class_id'] if 'class_id' in card else next(k for k in transport.resources if k.startswith('loyaltyClass/'))]['classTemplateInfo']['cardTemplateOverride']['cardRowTemplateInfos']
    paths=str(rows)
    assert 'accountId' not in paths and 'accountName' in paths and 'loyaltyPoints.balance' in paths
    assert 'accountIdLabel' not in transport.resources[next(k for k in transport.resources if k.startswith('loyaltyClass/'))]


def test_customer_rename_keeps_identity(setup,transport):
    store,sync,bid,cid,_=setup
    assert sync.sync(bid,cid)
    oid=store.card(bid,cid)['object_id']
    store.update_customer(bid,cid,{'name':'Alex nuevo','phone':'123456789'})
    assert sync.sync(bid,cid)
    assert transport.resources['loyaltyObject/'+oid]['accountName']=='Alex nuevo'


def test_pending_review_retry_does_not_reset_review_for_color_case(setup,transport):
    store,sync,bid,cid,_=setup
    transport.approved=False
    assert not sync.sync(bid,cid)
    class_resource=next(k for k in transport.resources if k.startswith('loyaltyClass/'))
    transport.resources[class_resource]['reviewStatus']='approved'
    transport.resources[class_resource]['hexBackgroundColor']='#183e37'
    transport.approved=True
    assert sync.sync(bid,cid)
    assert not any(m=='PATCH' and r.startswith('loyaltyClass/') for m,r,_ in transport.calls)
