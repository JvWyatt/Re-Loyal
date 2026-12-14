"""Composición y políticas del único producto activo."""
import json
import re
from datetime import date
import sqlite3
import time
from functools import wraps
from pathlib import Path

from flask import abort, g, redirect, render_template, request, send_from_directory, session, url_for

from domain.program import ASSETS, MAX_REWARD, MAX_STAMP_ICONS, SAMPLE_CODE, PlatformError, contrast_color, progress_field, progress_style
from services.card_art import cached_progress_art, render_card
from services.google_wallet import WalletError
from services.platform_service import PlatformService
from services.wallet_sync import WalletSync
from services.wallet_design import preview as wallet_preview
from services.card_service import qr_data
from web.navigation import build as build_navigation
from web.security import FormSecurityError, bound_csrf, csrf_token, require_csrf


def role(required):
    def decorate(view):
        @wraps(view)
        def guarded(*args, **kwargs):
            if not g.user:
                return redirect(url_for('auth.login'))
            if required == 'business' and g.user['role'] == 'admin':
                if not g.business_id:
                    return redirect(url_for('admin.index'))
            elif g.user['role'] != required:
                abort(403)
            return view(*args, **kwargs)
        return guarded
    return decorate


def register_platform(app, config, db_path, asset_dir):
    store = PlatformService(db_path, config)
    sync = WalletSync(store)
    uploads = Path(db_path).parent / 'uploads'
    app.extensions.update(platform=store, wallet_sync=sync, uploads=uploads, assets=Path(asset_dir))

    @app.before_request
    def identify():
        g.user = store.user(session.get('user_id'), session.get('auth_tag'))
        g.business_id = None
        if g.user:
            g.business_id = g.user['business_id'] if g.user['role'] == 'business' else session.get('managed_business_id')
            if g.business_id:
                try:
                    store.business(g.business_id)
                except PlatformError:
                    g.business_id = None
                    session.pop('managed_business_id', None)
        csrf_token()
        if request.method in ('POST', 'PUT', 'PATCH', 'DELETE'):
            require_csrf()

    @app.context_processor
    def globals_for_templates():
        managed = None
        if g.user and g.business_id and request.path.startswith('/business'):
            managed = store.business(g.business_id)
            with store.repo.read() as db:
                row = db.execute('SELECT draft,published FROM programs WHERE business_id=?',
                                 (g.business_id,)).fetchone()
            managed['logo'] = json.loads(row['published'] or row['draft'])['logo']
        raw_csrf = csrf_token()
        slug = g.get('customer_slug')
        management = bool(g.user) and not request.path.startswith('/p/')
        navigation = build_navigation(g.user if management else None, bool(managed), request.path) if management else (
            build_navigation(None, False, request.path, slug, True) if slug else None)
        admin_managing = bool(g.user and g.user['role'] == 'admin' and managed)
        return {'mode': config.mode, 'csrf': bound_csrf(raw_csrf, managed['id']) if admin_managing else raw_csrf,
                'csrf_raw': raw_csrf, 'user': g.user,
                'managed_business': managed, 'navigation': navigation, 'today': date.today().isoformat(), 'contrast': contrast_color, 'progress_style': progress_style, 'progress_field': progress_field,
                'max_stamp_icons': MAX_STAMP_ICONS, 'max_reward': MAX_REWARD,
                'public_art': bool(config.asset_base or config.public_base.startswith('https://')),
                'wallet_preview': wallet_preview, 'preview_qr': qr_data(SAMPLE_CODE), 'sample_code': SAMPLE_CODE,
                # En el espacio del cliente el arte es el del programa publicado (público y sin PII);
                # la vista de la tarjeta sustituye esta función por el arte ligado a su sesión.
                'stamp_preview': lambda p=None, balance=0: (url_for('program_art', slug=slug, balance=balance)
                    if slug else '/business/art/preview/' + str(balance) + '.png'),
                'app_environment': config.environment,
                'admin_managing': admin_managing, 'build': app.config['BUILD_ID']}

    @app.get('/healthz')
    def health():
        with store.repo.read() as db:
            version = db.execute('PRAGMA user_version').fetchone()[0]
            heartbeat = db.execute('SELECT MAX(last_seen) FROM worker_heartbeats').fetchone()[0]
            jobs = {r[0]: r[1] for r in db.execute('SELECT status,COUNT(*) FROM wallet_jobs GROUP BY status')}
        return {'status': 'ok', 'build': app.config['BUILD_ID'], 'schema': version,
                'worker': 'active' if heartbeat and int(time.time())-heartbeat < 120 else 'not_seen_or_stale',
                'jobs': jobs}, {'Cache-Control': 'no-store'}

    @app.after_request
    def version_header(response):
        response.headers['X-RELOYAL-Build'] = app.config['BUILD_ID']
        return response

    @app.errorhandler(PlatformError)
    @app.errorhandler(FormSecurityError)
    @app.errorhandler(WalletError)
    def safe_error(error):
        return render_template('platform/error.html', message=str(error)), 400

    @app.errorhandler(sqlite3.Error)
    @app.errorhandler(OSError)
    def storage_error(error):
        app.logger.error('Storage failure (%s)', type(error).__name__)
        return render_template('platform/error.html', message='No se pudo guardar la operación. Reintenta.'), 503

    @app.errorhandler(403)
    def forbidden(error):
        if 'user' not in g:  # rechazado antes de identificar la sesión (p. ej. guardia de red local)
            return error
        return render_template('platform/error.html', message='No tienes permiso para abrir esta sección.'), 403

    @app.errorhandler(413)
    def too_large(error):
        return render_template('platform/error.html', message='Archivo demasiado grande. Máximo 5 MB.'), 413

    @app.get('/')
    def index():
        if g.user:
            return redirect(url_for('admin.index' if g.user['role'] == 'admin' else 'business.index'))
        return redirect(url_for('auth.login'))

    @app.get('/assets/<name>')
    def shared_asset(name):
        if name not in ASSETS:
            abort(404)
        return send_from_directory(asset_dir, name)

    @app.get('/media/<name>')
    def uploaded_asset(name):
        if not re.fullmatch(r'[a-f0-9]{32}\.png', name):
            abort(404)
        return send_from_directory(uploads, name)

    @app.get('/art/<bid>/<int:revision>/<int:balance>.png')
    def wallet_art(bid, revision, balance):
        store.business(bid)
        with store.repo.read() as db:
            row = db.execute('SELECT design FROM program_versions WHERE business_id=? AND revision=?',
                             (bid, revision)).fetchone()
        if not row:
            abort(404)
        p = json.loads(row['design'])
        if not 0 <= balance <= p['goal']:
            abort(404)
        return app.response_class(render_card(p, balance, asset_dir, uploads), mimetype='image/png')

    @app.get('/art/program/<slug>/<int:balance>.png')
    def program_art(slug, balance):
        """Arte de progreso del programa publicado: sin sesión y sin datos personales.

        Es la imagen que ve el cliente en el alta y la que recibe Google Wallet; no incluye
        nombre, teléfono ni saldo real, así que puede servirse y cachearse como recurso público.
        """
        try:
            business = store.business(slug=slug)
            program = store.program(business['id'], True)
        except PlatformError:
            abort(404)
        if not 0 <= balance <= program['goal']:
            abort(404)
        image = cached_progress_art(program, balance, asset_dir, uploads)
        return app.response_class(image, mimetype='image/png',
                                  headers={'Cache-Control': 'public, max-age=300'})

    @app.get('/art/terms/<tid>/<int:balance>.png')
    def wallet_terms_art(tid, balance):
        """Sellos gráficos del pase: condiciones inmutables y sin datos personales."""
        if not re.fullmatch(r'[a-f0-9]{32}', tid):
            abort(404)
        with store.repo.read() as db:
            row = db.execute('SELECT body,business_id FROM loyalty_terms WHERE id=?', (tid,)).fetchone()
            current = db.execute('SELECT published,draft FROM programs WHERE business_id=?',
                                 (row['business_id'],)).fetchone() if row else None
        if not row or not current:
            abort(404)
        terms = json.loads(row['body'])
        # Diseño vigente (color, icono, estilo) con la meta de esas condiciones: las condiciones son
        # inmutables pero el diseño puede cambiar y debe llegar a las tarjetas ya emitidas.
        p = json.loads(current['published'] or current['draft'])
        p.update({k: terms[k] for k in ('goal', 'reward', 'conditions') if k in terms})
        if not 0 <= balance <= p['goal']:
            abort(404)
        return app.response_class(render_card(p, balance, asset_dir, uploads), mimetype='image/png',
                                  headers={'Cache-Control': 'public, max-age=300'})

    from web.auth import create_auth
    from web.admin import create_admin
    from web.business import create_business_blueprint
    from web.customer import create_customer_blueprint
    app.register_blueprint(create_auth(store))
    app.register_blueprint(create_admin(store))
    app.register_blueprint(create_business_blueprint(store, sync, config))
    app.register_blueprint(create_customer_blueprint(store, sync))
