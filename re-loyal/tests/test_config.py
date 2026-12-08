from config import Config
import pytest
from urllib.parse import urlparse
from tests.helpers import IMAGE_VARIABLES, gol_dorado_image_env


def test_injected_test_config_has_no_external_transport_by_default():
    config = Config({})
    assert config.mode == 'demo' and config.environment == 'test'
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
    assert config.mode == 'real' and config.environment == 'development'


def test_environment_takes_precedence(tmp_path, monkeypatch):
    monkeypatch.setattr('config.BASE_DIR', tmp_path)
    (tmp_path / '.env').write_text('GOOGLE_WALLET_MODE=demo\n')
    monkeypatch.setenv('GOOGLE_WALLET_MODE', 'real')
    assert Config().mode == 'real'


def test_gol_dorado_image_examples():
    config = Config(gol_dorado_image_env())
    assert list(config.stamp_images) == ['empty', 'normal', 'final']
    urls = [config.logo, *config.stamp_images.values()]
    filenames = ['gol_dorado_logo.png', 'gol_dorado_sello_vacio.png',
                 'gol_dorado_sello_normal.png', 'gol_dorado_sello_final.png']
    for url, filename in zip(urls, filenames):
        assert Config.valid_url(url)
        assert urlparse(url).hostname == 'raw.githubusercontent.com'
        assert urlparse(url).path == f'/JvWyatt/Re-Loyal/refs/heads/main/img/{filename}'
    assert config.mode == 'demo'


def test_stamp_images_optional_for_demo_and_real(real_config):
    expected = {'empty': '', 'normal': '', 'final': ''}
    assert Config({}).stamp_images == expected
    assert real_config.stamp_images == expected
    assert real_config.diagnostic()['ready']


def test_image_urls_trim_whitespace():
    values = gol_dorado_image_env()
    config = Config({key: f'  {value}  ' for key, value in values.items()})
    assert config.logo == values['GOOGLE_WALLET_LOGO_URL']
    for state in ('empty', 'normal', 'final'):
        assert config.stamp_images[state] == values[f'GOOGLE_WALLET_STAMP_{state.upper()}_URL']


def test_four_images_load_from_dotenv(tmp_path, monkeypatch):
    values = gol_dorado_image_env()
    monkeypatch.setattr('config.BASE_DIR', tmp_path)
    for key in IMAGE_VARIABLES:
        monkeypatch.setenv(key, '')
        monkeypatch.delenv(key)
    (tmp_path / '.env').write_text('\n'.join(f'{key}={value}' for key, value in values.items()))
    config = Config()
    assert config.logo == values['GOOGLE_WALLET_LOGO_URL']
    assert config.stamp_images == {state: values[f'GOOGLE_WALLET_STAMP_{state.upper()}_URL']
                                   for state in ('empty', 'normal', 'final')}


def test_image_environment_overrides_dotenv(tmp_path, monkeypatch):
    values = gol_dorado_image_env()
    monkeypatch.setattr('config.BASE_DIR', tmp_path)
    (tmp_path / '.env').write_text('\n'.join(f'{key}=' for key in IMAGE_VARIABLES))
    for key, value in values.items():
        monkeypatch.setenv(key, value)
    config = Config()
    assert config.logo == values['GOOGLE_WALLET_LOGO_URL']
    assert all(config.stamp_images.values())
