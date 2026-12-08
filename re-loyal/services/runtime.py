"""Identidad de versión y propietario del proceso local; sin llamadas externas."""
import hashlib
import json
import os
from pathlib import Path
import signal
import socket
import threading

from werkzeug.serving import make_server

ROOT = Path(__file__).resolve().parents[1]


def build_id(root=ROOT):
    digest = hashlib.sha256()
    paths = [root / 'app.py', root / 'config.py']
    paths.extend(root / name for name in ('requirements.txt', 'requirements.lock') if (root / name).is_file())
    for directory in ('web', 'domain', 'repositories', 'services', 'templates', 'static'):
        paths.extend(p for p in (root / directory).rglob('*')
                     if p.is_file() and '__pycache__' not in p.parts)
    for path in sorted(paths):
        digest.update(str(path.relative_to(root)).encode())
        digest.update(path.read_bytes())
    return digest.hexdigest()[:16]


class ProcessLock:
    """Lock del SO: recuperable tras crash, sin matar procesos ni borrar locks ajenos."""
    def __init__(self, database, role='web'):
        self.path = Path(database).with_suffix(f'.{role}.lock')
        self.handle = None

    def __enter__(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        if self.path.is_symlink():
            raise ValueError('El lock de ejecución no puede ser un enlace simbólico.')
        fd = os.open(self.path, os.O_RDWR | os.O_CREAT, 0o600)
        self.handle = os.fdopen(fd, 'r+')
        try:
            if os.name == 'nt':
                import msvcrt
                if self.path.stat().st_size == 0:
                    self.handle.write(' '); self.handle.flush()
                self.handle.seek(0)
                msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            self.handle.close(); self.handle = None
            raise ValueError('Ya hay un proceso de este servicio usando esta base de datos. Detén el anterior desde su terminal.') from None
        self.handle.seek(0); self.handle.truncate()
        self.handle.write(json.dumps({'pid': os.getpid()})); self.handle.flush()
        return self

    def __exit__(self, *args):
        if self.handle:
            if os.name == 'nt':
                import msvcrt
                self.handle.seek(0); msvcrt.locking(self.handle.fileno(), msvcrt.LK_UNLCK, 1)
            self.handle.close()


def check_port(host, port):
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        try:
            sock.bind((host, port))
        except OSError:
            raise ValueError(f'El puerto {port} está ocupado o no está disponible. No se inició otra copia.') from None


def print_runtime(config, build, host='127.0.0.1'):
    print(f'RE-LOYAL · build {build} · PID {os.getpid()}', flush=True)
    print(f'Entorno: {config.environment} · Google Wallet: {config.mode.upper()} (configuración local; OAuth no consultado)', flush=True)
    print(f'Base activa: {config.database.resolve()}', flush=True)
    print(f'Acceso: http://{host}:{config.port}/login · Detener: Ctrl+C', flush=True)
    if config.legacy_mode and config.environment != 'test':
        print('GOOGLE_WALLET_MODE es legado: desarrollo usa Google REAL; APP_ENV distingue entornos. No cambia el Demo Mode del emisor Google.', flush=True)


def serve(config, factory, *, host='127.0.0.1', before_serve=None, worker=None):
    if config.environment == 'production':
        raise ValueError('El servidor de desarrollo no sirve producción. Usa la fábrica WSGI y un supervisor de despliegue.')
    if config.environment == 'test':
        raise ValueError('APP_ENV=test está reservado a pruebas automatizadas, no al servidor del producto.')
    with ProcessLock(config.database):
        check_port(host, config.port)
        config.ensure_session_key()
        if before_serve:
            before_serve()
        app = factory()
        server = make_server(host, config.port, app, threaded=True)
        previous = None
        if threading.current_thread() is threading.main_thread():
            previous = signal.signal(signal.SIGTERM, lambda *_: (_ for _ in ()).throw(KeyboardInterrupt()))
        try:
            if worker:
                worker.start()
            print_runtime(config, app.config['BUILD_ID'], host)
            if worker:
                server.timeout = 1
                while worker.alive():
                    server.handle_request()
                raise ValueError('El worker terminó inesperadamente. Servidor detenido; los trabajos permanecen en la base.')
            else:
                server.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            server.server_close()
            if worker:
                worker.stop()
            if previous is not None:
                signal.signal(signal.SIGTERM, previous)
            print('RE-LOYAL detenido. Los trabajos durables permanecen en la base.', flush=True)
