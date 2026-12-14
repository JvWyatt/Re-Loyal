"""Punto de entrada: fábrica Flask y comandos locales, sin lógica de negocio."""
import argparse
from pathlib import Path
from urllib.parse import urlparse

from flask import Flask

from config import Config
from domain.program import PlatformError
from services.google_wallet import GoogleWallet, WalletError
from services.runtime import build_id, serve, print_runtime, ProcessLock
from repositories.migrations import migrate, CURRENT_VERSION
from services.wallet_worker import WorkerProcess, WalletWorker
from web import register_web
from web.security import install_security
from web.pwa import register_pwa


def create_app(config=None, *, database_path=None):
    config = config or Config()
    if database_path is not None:
        config.database = Path(database_path)
        config.secret_file = config.database.parent / 'session.key'
    config.ensure_session_key()
    if config.environment == 'production':
        config.validate_runtime()
    app = Flask(__name__)
    # Lax conserva el acceso al volver desde QR/Wallet; todos los POST siguen con CSRF.
    app.config.update(SECRET_KEY=config.secret, MAX_CONTENT_LENGTH=6 * 1024 * 1024,
                      SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE='Lax',
                      BUILD_ID=build_id(), APP_ENV=config.environment)
    app.config['TRUSTED_HOSTS'] = ['127.0.0.1', 'localhost']
    for origin in (config.public_base, config.asset_base):
        if origin:
            app.config['TRUSTED_HOSTS'].append(urlparse(origin).hostname)
    if config.public_base:
        app.config['SESSION_COOKIE_SECURE'] = config.public_base.startswith('https://')
    root = Path(__file__).resolve().parent
    install_security(app, config)
    register_web(app, config, database_path or config.database, root.parent / 'img')
    register_pwa(app)
    return app


def main(argv=None):
    parser = argparse.ArgumentParser(description='RE-LOYAL: servidor y comandos de administración.')
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--migrate', action='store_true', help='Crea o migra la base SQLite (con copia previa) y termina.')
    mode.add_argument('--create-admin', metavar='CORREO',
                      help='Crea una cuenta de administrador de plataforma pidiendo la contraseña.')
    mode.add_argument('--restore-demo', action='store_true',
                      help='Reconstruye el entorno de demostración (Gol Dorado, ~10 clientes). Archiva la base actual; servicios detenidos.')
    mode.add_argument('--check-config', action='store_true', help='Valida la configuración sin arrancar ni llamar a Google.')
    mode.add_argument('--check-wallet', action='store_true', help='Comprueba credenciales de Google Wallet (solo lectura).')
    mode.add_argument('--sync-wallet', action='store_true', help='Encola las tarjetas pendientes de Wallet; no llama a Google.')
    mode.add_argument('--worker', action='store_true', help='Worker de Google Wallet en primer plano (servidor).')
    parser.add_argument('--port', type=int, help='Puerto temporal; no modifica .env.')
    args = parser.parse_args(argv)
    try:
        settings = Config()
        if args.port is not None:
            if not 1 <= args.port <= 65535:
                raise ValueError('El puerto debe estar entre 1 y 65535.')
            settings.port = args.port
        if args.check_wallet:
            GoogleWallet(settings).check_access()
            print('RE-LOYAL: credenciales cargadas; OAuth y consulta de LoyaltyClass correctos. '
                  'No se crearon recursos.')
            return 0
        if args.migrate:
            with ProcessLock(settings.database), ProcessLock(settings.database, 'worker'):
                backups = migrate(settings.database)
            print(f'Base migrada a v{CURRENT_VERSION}. Copias previas: {len(backups)}. No se llamó a Google.')
            return 0
        if args.restore_demo:
            if settings.environment == 'production':
                raise ValueError('No se restaura la demostración en producción.')
            from services.demo import restore_demo
            with ProcessLock(settings.database), ProcessLock(settings.database, 'worker'):
                result = restore_demo(settings)
            print(f"Demostración lista: cuentas {result['accounts']}, {result['real_customers']} cliente(s) real(es) "
                  f"conservado(s), {result['demo_customers']} cliente(s) de demostración.")
            if result['backup']:
                print('Base anterior archivada en:', result['backup'])
            return 0
        settings.validate_runtime()
        if settings.mode == 'real':
            GoogleWallet(settings).load_credentials()
        if args.check_config:
            print_runtime(settings, build_id())
            print('Solo diagnóstico local: no se iniciaron servicios ni se llamó a Google.')
            return 0
        if args.worker:
            import signal
            from threading import Event
            from services.platform_service import PlatformService
            stop = Event()
            previous = signal.signal(signal.SIGTERM, lambda *_: stop.set())
            try:
                WalletWorker(PlatformService(settings.database, settings)).run(stop)
            except KeyboardInterrupt:
                stop.set()
            finally:
                signal.signal(signal.SIGTERM, previous)
            return 0
        if args.create_admin:
            from getpass import getpass
            from services.platform_service import PlatformService
            password = getpass('Contraseña (mínimo 12 caracteres): ')
            if password != getpass('Repítela: '):
                raise ValueError('Las contraseñas no coinciden.')
            migrate(settings.database)
            try:
                PlatformService(settings.database, settings).create_admin(args.create_admin, password)
            except PlatformError as exc:
                raise ValueError(str(exc)) from None
            print('Administrador creado. Entra en /login y crea el local desde «Negocios».')
            return 0
        if args.sync_wallet:
            with ProcessLock(settings.database), ProcessLock(settings.database, 'worker'):
                app = create_app(settings)
                print('Pendientes registrados:', WalletWorker(app.extensions['platform']).adopt_pending())
            print('No se llamó a Google. El próximo arranque procesará esos trabajos.')
            return 0
    except (ValueError, WalletError) as exc:
        print(str(exc))
        return 1
    try:
        serve(settings, lambda: create_app(settings), host='127.0.0.1',
              before_serve=lambda: migrate_for_startup(settings), worker=WorkerProcess(settings))
    except ValueError as exc:
        print(str(exc))
        return 1
    return 0


def migrate_for_startup(settings):
    with ProcessLock(settings.database, 'worker'):
        backups = migrate(settings.database)
    if backups:
        print(f'Migración SQLite completada; {len(backups)} copias previas privadas.', flush=True)


if __name__ == '__main__':
    raise SystemExit(main())
