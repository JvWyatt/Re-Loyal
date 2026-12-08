"""Punto de entrada compatible: fábrica Flask y comandos locales, sin lógica de negocio."""
import argparse
from pathlib import Path
from urllib.parse import urlparse

from flask import Flask

from config import Config
from services.google_wallet import GoogleWallet, WalletError
from services.lan_service import detect_lan_ip, private_ipv4
from services.runtime import build_id, serve, print_runtime, ProcessLock
from repositories.migrations import migrate, CURRENT_VERSION
from services.wallet_worker import WorkerProcess, WalletWorker
from web import register_web
from web.security import install_security
from web.pwa import register_pwa


def create_app(config=None, *, lan_ip=None, database_path=None):
    config = config or Config()
    if database_path is not None:
        config.database = Path(database_path)
        config.secret_file = config.database.parent / 'session.key'
    config.ensure_session_key()
    if config.environment == 'production':
        config.validate_runtime()
    if lan_ip and (config.mode != 'demo' or not private_ipv4(lan_ip)):
        raise ValueError('Pruebas LAN bloqueadas: requieren GOOGLE_WALLET_MODE=demo y una IPv4 privada.')
    app = Flask(__name__)
    # Lax conserva el acceso al volver desde QR/Wallet; todos los POST siguen con CSRF.
    app.config.update(SECRET_KEY=config.secret, MAX_CONTENT_LENGTH=6 * 1024 * 1024,
                      SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE='Lax', DEMO_LAN_IP=lan_ip,
                      BUILD_ID=build_id(), APP_ENV=config.environment)
    app.config['TRUSTED_HOSTS'] = ['127.0.0.1', 'localhost']
    for origin in (config.public_base,config.asset_base):
        if origin:
            app.config['TRUSTED_HOSTS'].append(urlparse(origin).hostname)
    if config.public_base:
        app.config['SESSION_COOKIE_SECURE'] = config.public_base.startswith('https://')
    if lan_ip:
        app.config['TRUSTED_HOSTS'] = [lan_ip, '127.0.0.1', 'localhost']
    root = Path(__file__).resolve().parent
    install_security(app, config, lan_ip)
    register_web(app, config, database_path or config.database, root.parent / 'img')
    register_pwa(app)
    return app


def main(argv=None):
    parser = argparse.ArgumentParser(description='RE-LOYAL: servidor local o diagnóstico de Wallet.')
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--check-wallet', action='store_true',
                      help='Comprueba credenciales/OAuth y consulta clases sin crear tarjetas; funciona en demo.')
    mode.add_argument('--lan-test', action='store_true',
                       help='Pruebas móviles en Wi-Fi privada; exige DEMO. Nunca emite tarjetas.')
    mode.add_argument('--seed-demo', action='store_true', help='Crea cuentas ficticias explícitamente; no sobrescribe datos.')
    mode.add_argument('--sync-wallet', action='store_true', help='Adopta hasta 25 pendientes históricos en la cola; no llama a Google. Se procesan en el siguiente arranque.')
    mode.add_argument('--check-config', action='store_true', help='Valida configuración y muestra versión sin arrancar ni llamar a Google.')
    mode.add_argument('--migrate', action='store_true', help='Migra SQLite con backup previo, sin arrancar servicios ni llamar a Google.')
    mode.add_argument('--init-push', action='store_true', help='Genera la clave VAPID local para avisos PWA; no arranca servicios ni llama a Google.')
    mode.add_argument('--worker', action='store_true', help='Worker foreground sobre base ya migrada; para supervisor WSGI, no otro servidor web.')
    parser.add_argument('--lan-ip', help='IPv4 privada de la computadora si la detección elige otra interfaz.')
    parser.add_argument('--port', type=int, help='Puerto temporal; no modifica .env.')
    parser.add_argument('--loyalty-tests', action='store_true',
                        help='Habilita sellos personalizados y nuevo ciclo de pruebas para negocios autenticados.')
    parser.add_argument('--lan-business', action='store_true',
                        help='Con --lan-test permite login de negocios en Wi-Fi privada; HTTP, solo pruebas ficticias.')
    args = parser.parse_args(argv)
    if args.lan_ip and not args.lan_test:
        parser.error('--lan-ip requiere --lan-test')
    if args.lan_business and not args.lan_test:
        parser.error('--lan-business requiere --lan-test')
    try:
        settings = Config()
        settings.lan_business = args.lan_business
        if args.loyalty_tests:
            settings.test_tools = True
        if args.port is not None:
            if not 1 <= args.port <= 65535:
                raise ValueError('El puerto debe estar entre 1 y 65535.')
            settings.port = args.port
        lan_ip = None
        if args.lan_test:
            if settings.mode != 'demo':
                raise ValueError('Pruebas LAN bloqueadas: GOOGLE_WALLET_MODE debe ser demo. No se cambió el modo.')
            lan_ip = args.lan_ip or detect_lan_ip()
            if not private_ipv4(lan_ip):
                raise ValueError('--lan-ip debe ser una IPv4 privada de tu red Wi-Fi, no una dirección pública.')
        if args.check_wallet:
            GoogleWallet(settings).check_access()
            print('RE-LOYAL: credenciales cargadas; OAuth y consulta de LoyaltyClass correctos. '
                  'No se crearon recursos ni se verificó el guardado de tarjetas.')
            return 0
        if args.migrate:
            with ProcessLock(settings.database), ProcessLock(settings.database, 'worker'):
                backups = migrate(settings.database)
            print(f'Base migrada a v{CURRENT_VERSION}. Copias previas: {len(backups)}. No se llamó a Google.')
            return 0
        if args.init_push:
            from services.push import ensure_vapid, readiness
            ensure_vapid(settings.vapid_file)
            status = readiness(settings)
            print('Clave VAPID local lista.' if status['ready'] else
                  'Clave VAPID generada. ' + status['reason'])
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
        if args.seed_demo or args.sync_wallet:
            with ProcessLock(settings.database), ProcessLock(settings.database, 'worker'):
                if args.seed_demo:
                    if settings.environment == 'production':
                        raise ValueError('No se permite seed-demo en producción.')
                    migrate(settings.database)
                app = create_app(settings)
                if args.seed_demo:
                    app.extensions['platform'].seed()
                    print('Cuentas ficticias creadas. Consulta README.md; cambia las claves antes de cualquier exposición pública.')
                else:
                    print('Pendientes históricos registrados:', WalletWorker(app.extensions['platform']).adopt_pending())
                    print('No se llamó a Google. El próximo arranque procesará esos trabajos autorizados.')
            return 0
    except (ValueError, WalletError) as exc:
        print(str(exc))
        return 1
    if lan_ip:
        print('PRUEBA LAN · SOLO DATOS FICTICIOS · HTTP sin cifrado · sin Google Wallet')
        print(f'Teléfono / QR público: http://{lan_ip}:{settings.port}/p/gol-dorado')
        print(f'Programa y QR (solo computadora): http://127.0.0.1:{settings.port}/business/')
        print(f'Clientes y sellos (solo computadora): http://127.0.0.1:{settings.port}/business/customers')
        if settings.lan_business:
            print(f'NEGOCIOS EN WI-FI habilitados: http://{lan_ip}:{settings.port}/login · solo datos ficticios')
            print('Cámara en vivo requiere HTTPS/localhost. En HTTP puedes usar foto del QR o código manual.')
        print('Si la IP pertenece a VPN/otra interfaz, reinicia con --lan-ip IP_DE_TU_WIFI. Detener: Ctrl+C.')
    try:
        serve(settings, lambda: create_app(settings, lan_ip=lan_ip),
              host='0.0.0.0' if lan_ip else '127.0.0.1',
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
