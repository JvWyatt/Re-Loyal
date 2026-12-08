"""Arranque y entorno: sin servidor del usuario ni llamadas Google."""
import json
from pathlib import Path
import socket

import pytest

from config import Config
from services.runtime import ProcessLock, build_id, check_port


def test_development_is_real_even_with_legacy_demo():
    config = Config({'APP_ENV': 'development', 'GOOGLE_WALLET_MODE': 'demo'})
    assert config.environment == 'development' and config.mode == 'real'


def test_session_key_persists_without_changing_env(tmp_path):
    values = {'APP_ENV': 'development', 'PLATFORM_DATABASE': str(tmp_path / 'p.db')}
    first = Config(values); first.ensure_session_key()
    second = Config(values); second.ensure_session_key()
    assert first.secret == second.secret and len(first.secret) == 64
    assert first.secret_file.stat().st_mode & 0o077 == 0
    assert not (tmp_path / 'p.db').exists()


def test_explicit_session_key_does_not_create_file(tmp_path):
    config = Config({'APP_ENV': 'development', 'SECRET_KEY': 'explicit',
                     'PLATFORM_DATABASE': str(tmp_path / 'p.db')})
    config.ensure_session_key()
    assert config.secret == 'explicit' and not config.secret_file.exists()


def test_production_never_generates_ephemeral_key(tmp_path):
    config = Config({'APP_ENV': 'production', 'PLATFORM_DATABASE': str(tmp_path / 'p.db')})
    with pytest.raises(ValueError, match='SECRET_KEY'):
        config.ensure_session_key()
    assert not config.secret_file.exists()


def test_invalid_environment_rejected():
    with pytest.raises(ValueError, match='APP_ENV'):
        Config({'APP_ENV': 'unknown'})


def test_single_process_lock_recovers_and_does_not_delete_owner(tmp_path):
    path = tmp_path / 'p.db'
    with ProcessLock(path):
        with pytest.raises(ValueError, match='Ya hay un proceso'):
            with ProcessLock(path):
                pass
    with ProcessLock(path):
        pass
    assert not path.exists()


def test_port_busy_fails_without_starting_second_server():
    with socket.socket() as owner:
        owner.bind(('127.0.0.1', 0))
        with pytest.raises(ValueError, match='ocupado'):
            check_port('127.0.0.1', owner.getsockname()[1])


def test_build_changes_for_source_not_private_data(tmp_path):
    (tmp_path / 'app.py').write_text('one')
    (tmp_path / 'config.py').write_text('config')
    first = build_id(tmp_path)
    (tmp_path / '.env').write_text('private')
    assert build_id(tmp_path) == first
    (tmp_path / 'app.py').write_text('two')
    assert build_id(tmp_path) != first


def test_health_and_assets_identify_same_build(tmp_path):
    from app import create_app
    app = create_app(Config({}), database_path=tmp_path / 'p.db')
    client = app.test_client()
    health = client.get('/healthz')
    build = health.get_json()['build']
    assert health.headers['X-RELOYAL-Build'] == build
    html = client.get('/login').get_data(as_text=True)
    assert f'?v={build}' in html and f'Versión {build}' in html
    assert str(tmp_path) not in health.get_data(as_text=True)


def test_local_diagnostic_does_not_create_app_or_call_api(real_config, monkeypatch, capsys):
    from app import main
    monkeypatch.setattr('app.Config', lambda: real_config)
    monkeypatch.setattr('app.create_app', lambda *a, **kw: pytest.fail('Creó aplicación'))
    monkeypatch.setattr('app.GoogleWallet.authorized_session', lambda *a, **kw: pytest.fail('Llamó a Google'))
    assert main(['--check-config']) == 0
    assert 'Solo diagnóstico local' in capsys.readouterr().out


def test_development_server_refuses_production_and_test_before_creating_app(tmp_path):
    from services.runtime import serve
    for environment in ('test', 'production'):
        config = Config({'APP_ENV': environment, 'PLATFORM_DATABASE': str(tmp_path / 'p.db')})
        with pytest.raises(ValueError):
            serve(config, lambda: pytest.fail('Creó aplicación'))
    assert not (tmp_path / 'p.db').exists()
