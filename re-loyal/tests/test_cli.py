from app import main
from config import Config
from services.google_wallet import WalletError


def test_read_only_command(monkeypatch, capsys):
    monkeypatch.setattr('app.Config', lambda: Config({}))
    monkeypatch.setattr('app.GoogleWallet.check_access', lambda self: True)
    def forbidden(*args, **kwargs):
        raise AssertionError('El diagnóstico no debe iniciar Flask ni emitir tarjetas')
    monkeypatch.setattr('app.create_app', forbidden)
    monkeypatch.setattr('app.GoogleWallet.prepare', forbidden)
    assert main(['--check-wallet']) == 0
    assert 'No se crearon recursos' in capsys.readouterr().out


def test_read_only_failure(monkeypatch, capsys):
    monkeypatch.setattr('app.Config', lambda: Config({}))
    def fail(self):
        raise WalletError('Cuenta de servicio no autorizada.')
    monkeypatch.setattr('app.GoogleWallet.check_access', fail)
    assert main(['--check-wallet']) == 1
    assert 'no autorizada' in capsys.readouterr().out
