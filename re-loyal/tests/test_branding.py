"""El logo oficial se sirve sin reinterpretaciones ni cambios de marca local."""
from pathlib import Path
import hashlib

from tests.test_platform import platform, login


def test_official_logo_is_exact_original(platform):
    app, store, bid = platform
    root = Path(__file__).resolve().parents[2]
    # Recurso canónico existente, fijado en el baseline: no reconstruir un original ausente.
    original = (root / 're-loyal/static/images/RL.png').read_bytes()
    assert hashlib.sha256(original).hexdigest() == 'f60b9e4e12fd179cff57fce887277d077d7e4d68f5185f694c08330ab048f616'
    client = app.test_client()
    response = client.get('/static/images/RL.png')
    assert response.status_code == 200 and response.mimetype == 'image/png'
    assert response.data == original
    html = client.get('/login').get_data(as_text=True)
    assert 'class="platform-logo"' in html and '<span>RE-LOYAL</span>' in html
    assert 'rel="icon"' in html
    login(client)
    html = client.get('/business/').get_data(as_text=True)
    assert '/static/images/RL.png' in html
    assert store.program(bid)['logo'] in html
