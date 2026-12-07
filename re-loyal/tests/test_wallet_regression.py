"""Google devuelve enums legacy: normalizarlos sin relajar identidad."""
import copy

import pytest

from services.card_service import identifiers, validate
from services.google_wallet import GoogleWallet, WalletError, payloads
from tests.helpers import mock_session


def test_retry_legacy_get_only(card, real_config, monkeypatch):
    session = mock_session(monkeypatch,[404,200,200,200],legacy_object=True)
    data=validate(card); ids=identifiers(data,real_config);wallet=GoogleWallet(real_config)
    wallet.prepare(data,ids);wallet.prepare(data,ids)
    assert [c.args[0] for c in session.request.call_args_list]==['GET','GET','POST','GET']


@pytest.mark.parametrize('state',['ACTIVE','active'])
@pytest.mark.parametrize('barcode_type',['QR_CODE','qrCode'])
def test_normalization_non_mutating(card,real_config,state,barcode_type):
    data=validate(card);_,expected=payloads(data,identifiers(data,real_config),real_config)
    actual=copy.deepcopy(expected);actual['state']=state;actual['barcode']['type']=barcode_type
    original=copy.deepcopy(actual);GoogleWallet.verify_object(actual,expected)
    assert actual==original


@pytest.mark.parametrize('key,value',[('id','other'),('classId','other'),('accountId','other'),
    ('accountName','other'),('state','inactive'),('state',None),('state',['ACTIVE'])])
def test_conflicting_identity_rejected(card,real_config,key,value):
    data=validate(card);_,expected=payloads(data,identifiers(data,real_config),real_config)
    actual=copy.deepcopy(expected);actual[key]=value
    with pytest.raises(WalletError):GoogleWallet.verify_object(actual,expected)


def test_qr_mismatch_rejected(card,real_config):
    data=validate(card);_,expected=payloads(data,identifiers(data,real_config),real_config)
    actual=copy.deepcopy(expected);actual['barcode']['value']='other'
    with pytest.raises(WalletError):GoogleWallet.verify_object(actual,expected)
