"""Regresiones puras de QR/validación del adaptador histórico conservado."""
import re
from uuid import UUID

import pytest

from config import Config
from services.card_service import ValidationError, identifiers, qr_data, validate


def test_validation(card):
    assert validate(card)['stamps'] == 8


@pytest.mark.parametrize('key,value', [('business',''),('customer',''),('primary','red'),
    ('secondary','#GGGGGG'),('stamps','0'),('stamps','1.5'),('stamps','101'),('email','bad@')])
def test_invalid(card,key,value):
    with pytest.raises(ValidationError):
        validate({**card,key:value})


def test_historical_identifiers(card):
    data=validate(card);config=Config({})
    a,b=identifiers(data,config),identifiers(data,config)
    assert a['class_id']==b['class_id'] and a['object_id']!=b['object_id']
    UUID(a['customer_id'])
    assert re.fullmatch(r'demo\.[A-Za-z0-9_.-]+',a['class_id'])


def test_qr_generated_locally():
    assert qr_data('opaque-card-id').startswith('data:image/png;base64,iVBOR')
