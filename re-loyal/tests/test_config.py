from config import Config
import pytest


def test_defaults_are_demo():
    config = Config({})
    assert config.mode == 'demo'
    assert not config.diagnostic()['ready']


def test_incomplete_real(tmp_path):
    config = Config({'GOOGLE_WALLET_MODE': 'real',
                     'GOOGLE_WALLET_SERVICE_ACCOUNT_FILE': str(tmp_path / 'missing.json')})
    state = config.diagnostic()
    assert not state['ready']
    assert not state['issuer_configured']
    assert not state['credentials_detected']
    assert str(tmp_path) not in str(state)


def test_detected_is_not_authorized(real_config):
    state = real_config.diagnostic()
    assert state['ready'] and state['credentials_detected']
    assert 'No comprobada' in state['authorization']


def test_invalid_mode_and_suffix():
    config = Config({'GOOGLE_WALLET_MODE': 'invalid', 'GOOGLE_WALLET_CLASS_SUFFIX': 'bad/suffix'})
    assert not config.diagnostic()['ready']
    assert any('Sufijo' in x for x in config.diagnostic()['issues'])


@pytest.mark.parametrize('origin', ['https://user:password@example.com', 'https://example.com/path',
                                   'https://example.com?q=x', 'https://[bad', 'https://example.com:bad'])
def test_invalid_origin(real_config, origin):
    real_config.origins = [origin]
    assert 'Orígenes web inválidos.' in real_config.diagnostic()['issues']


@pytest.mark.parametrize('port', ['0', '65536', 'bad'])
def test_invalid_port(port):
    with pytest.raises(ValueError, match='PORT debe'):
        Config({'PORT': port})


def test_dotenv_loaded_from_project(tmp_path, monkeypatch):
    monkeypatch.setattr('config.BASE_DIR', tmp_path)
    for key in ('GOOGLE_WALLET_ISSUER_ID', 'GOOGLE_WALLET_SERVICE_ACCOUNT_FILE', 'GOOGLE_WALLET_MODE'):
        monkeypatch.setenv(key, '')  # Registrar restauración incluso si dotenv añade la variable.
        monkeypatch.delenv(key, raising=False)
    (tmp_path / '.env').write_text('GOOGLE_WALLET_ISSUER_ID=3388000000023206440\n'
                                 'GOOGLE_WALLET_SERVICE_ACCOUNT_FILE=credentials/original.json\n'
                                 'GOOGLE_WALLET_MODE=demo\n')
    config = Config()
    assert config.issuer == '3388000000023206440'
    assert config.credentials_file == tmp_path / 'credentials/original.json'
    assert config.mode == 'demo'


def test_environment_takes_precedence(tmp_path, monkeypatch):
    monkeypatch.setattr('config.BASE_DIR', tmp_path)
    (tmp_path / '.env').write_text('GOOGLE_WALLET_MODE=demo\n')
    monkeypatch.setenv('GOOGLE_WALLET_MODE', 'real')
    assert Config().mode == 'real'
