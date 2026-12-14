import io
import json
import re
import warnings
from uuid import uuid4

from flask import Blueprint, abort, current_app, flash, g, redirect, render_template, request, url_for
from PIL import Image, ImageOps

from domain.program import PlatformError, validate_program
from services.card_service import qr_data
from services.messaging import MAX_BODY, OPTIONS, SEGMENTS, Messaging
from services.platform_service import uid
from web.platform import role

PAGE_SIZE = 25


def create_business_blueprint(store, sync, config):
    bp = Blueprint('business', __name__, url_prefix='/business')
    bp.before_request(role('business')(lambda: None))
    messaging = Messaging(store)

    def tenant():
        return g.business_id

    @bp.before_request
    def context_guard():
        if request.method == 'POST':
            supplied = request.form.get('business_context')
            if supplied and supplied != tenant():
                raise PlatformError('El local activo cambió en otra pestaña. Vuelve a seleccionarlo antes de guardar.')

    def public_url():
        b = store.business(tenant())
        ip = current_app.config.get('DEMO_LAN_IP')
        base = f'http://{ip}:{config.port}' if ip else (config.public_base or request.host_url.rstrip('/'))
        return base + '/p/' + b['slug']

    def editor_data():
        data = request.form.to_dict()
        # Los detalles opcionales no se envían cuando están ocultos; conserva su texto.
        current = store.program(tenant())
        for key in ('description', 'reward', 'conditions'):
            if key not in request.form:
                data[key] = current.get(key, '')
        data['final_special'] = request.form.get('final_special') == 'yes'
        data['apple'] = {'logo_text': request.form.get('apple_logo_text', ''),
                         'strip': request.form.get('apple_strip', 'yes') == 'yes'}
        current_design = store.program(tenant())
        for key, fallback in (('progress_style', 'stamps'), ('stamp_icon', ''), ('final_icon', '')):
            if key not in request.form:  # formularios antiguos no borran la elección guardada
                data[key] = current_design.get(key, fallback)
        data['visible_fields'] = request.form.getlist('visible_fields')
        labels, values = request.form.getlist('field_label'), request.form.getlist('field_value')
        field_types = request.form.getlist('field_type')
        data['custom_fields'] = [
            {'label': label, 'value': value,
             'type': field_types[index] if index < len(field_types) else 'text'}
            for index, (label, value) in enumerate(zip(labels, values))
            if label.strip() or value.strip()]
        return data

    @bp.post('/program/preview')
    def program_preview():
        program = validate_program(editor_data())
        with store.repo.read() as db:
            for key in ('logo','reward_image','stamp_icon','final_icon'):
                if program.get(key,'').startswith('/media/') and not db.execute(
                    'SELECT 1 FROM media WHERE filename=? AND business_id=?', (program[key][7:],tenant())).fetchone():
                    raise PlatformError('La imagen no pertenece a tu negocio.')
        return render_template('platform/preview.html', program=program)

    @bp.get('/art/preview/<int:balance>.png')
    def stamp_preview_art(balance):
        """Misma imagen que recibirá Wallet, con los ajustes aún sin guardar del editor."""
        from services.card_art import render_progress_art
        program = store.program(tenant())
        requested_logo = request.args.get('logo')
        if requested_logo:
            if requested_logo != program['logo']:
                abort(404)
            program = dict(program, logo=requested_logo)
        style = request.args.get('style')
        if style:
            if style not in ('stamps', 'bar'):
                abort(404)
            program = dict(program, progress_style=style)
        primary = request.args.get('primary')
        if primary:
            if not re.fullmatch(r'#[A-Fa-f0-9]{6}', primary):
                abort(404)
            program = dict(program, primary=primary.upper())
        goal = request.args.get('goal')
        if goal:
            if not goal.isdigit() or not 1 <= int(goal) <= 30:
                abort(404)
            program = dict(program, goal=int(goal))
        for param, key in (('icon', 'stamp_icon'), ('final', 'final_icon')):
            if param in request.args:
                value = request.args.get(param, '')
                if value:
                    with store.repo.read() as db:
                        owned = re.fullmatch(r'/media/[a-f0-9]{32}\.png', value) and db.execute(
                            'SELECT 1 FROM media WHERE filename=? AND business_id=?', (value[7:], tenant())).fetchone()
                    if not owned:
                        abort(404)
                program = dict(program, **{key: value})
        if 'special' in request.args:
            program = dict(program, final_special=request.args.get('special') == '1')
        target = request.args.get('target', 'google')
        if target not in ('google', 'apple') or not 0 <= balance <= program['goal']:
            abort(404)
        image = render_progress_art(program, balance, current_app.extensions['assets'],
                                    current_app.extensions['uploads'], target=target)
        return current_app.response_class(image, mimetype='image/png', headers={'Cache-Control': 'no-store'})

    ICON_SETS = 'mdi,lucide,tabler,ph,ri,material-symbols,twemoji,fluent-emoji-flat'

    @bp.get('/icons/search')
    def icon_search():
        """Búsqueda en Iconify (API gratuita, iconos abiertos). Solo se envía el texto buscado."""
        import requests
        query = re.sub(r'[^\w\- ]', '', request.args.get('q', ''), flags=re.UNICODE).strip()[:40]
        if len(query) < 2:
            return {'icons': []}
        store.limit('icons:' + tenant(), 120)
        try:
            reply = requests.get('https://api.iconify.design/search',
                                 params={'query': query, 'limit': 48, 'prefixes': ICON_SETS}, timeout=6)
            names = reply.json().get('icons', []) if reply.ok else None
        except (requests.RequestException, ValueError):
            names = None
        if names is None:
            return {'icons': [], 'error': 'La biblioteca en línea no responde ahora. Usa un sugerido o sube tu imagen.'}, 502
        return {'icons': [n for n in names if re.fullmatch(r'[a-z0-9-]{1,40}:[a-z0-9-]{1,80}', n)][:48]}, {'Cache-Control': 'private, max-age=300'}

    @bp.get('/icons/svg/<prefix>/<name>.svg')
    def icon_svg(prefix, name):
        import requests
        if not re.fullmatch(r'[a-z0-9-]{1,40}', prefix) or not re.fullmatch(r'[a-z0-9-]{1,80}', name) \
                or prefix not in ICON_SETS.split(','):
            abort(404)
        # Cada icono se pide una sola vez: la biblioteca gratuita limita las peticiones.
        cached = current_app.extensions['uploads'].parent / 'icon-cache' / f'{prefix}--{name}.svg'
        if cached.is_file():
            content = cached.read_bytes()
        else:
            try:
                reply = requests.get(f'https://api.iconify.design/{prefix}/{name}.svg', params={'height': 256}, timeout=6)
            except requests.RequestException:
                abort(502)
            if reply.status_code == 429:
                abort(429)
            if not reply.ok or len(reply.content) > 200000 or b'<script' in reply.content.lower():
                abort(404)
            content = reply.content
            cached.parent.mkdir(parents=True, exist_ok=True)
            cached.write_bytes(content)
        return current_app.response_class(content, mimetype='image/svg+xml', headers={
            'Cache-Control': 'private, max-age=86400', 'Content-Security-Policy': "default-src 'none'; style-src 'unsafe-inline'"})

    @bp.post('/upload')
    def upload():
        purpose = request.form.get('purpose','logo')
        if purpose not in ('logo','reward_image','stamp_icon'):
            raise PlatformError('Tipo de imagen inválido.')
        upload = request.files.get('image')
        if not upload:
            raise PlatformError('Selecciona una imagen PNG/JPEG/WebP.')
        raw = upload.stream.read(5 * 1024 * 1024 + 1)
        if len(raw) > 5 * 1024 * 1024:
            abort(413)
        try:
            with warnings.catch_warnings():
                warnings.simplefilter('error', Image.DecompressionBombWarning)
                with Image.open(io.BytesIO(raw)) as image:
                    if image.format not in ('PNG', 'JPEG', 'WEBP') or image.width * image.height > 10000000:
                        raise ValueError
                    image = ImageOps.exif_transpose(image).convert('RGBA')
                    image.thumbnail((1200, 1200))
                    if purpose == 'stamp_icon':
                        image.thumbnail((512, 512))
                    out = io.BytesIO()
                    image.save(out, 'PNG', optimize=True)
        except (OSError, ValueError, Image.DecompressionBombWarning, Image.DecompressionBombError):
            raise PlatformError('Imagen inválida o demasiado grande. No se aceptan SVG ni archivos ejecutables.') from None
        name = uuid4().hex + '.png'
        path = current_app.extensions['uploads']
        path.mkdir(parents=True, exist_ok=True)
        (path / name).write_bytes(out.getvalue())
        with store.repo.transaction() as db:
            db.execute('INSERT INTO media VALUES(?,?)', (name, tenant()))
        if request.accept_mimetypes.best == 'application/json':
            return {'url': '/media/' + name}
        flash('Imagen subida: /media/' + name + ' — úsala en un campo del editor.')
        return redirect(url_for('business.program'), 303)

    @bp.get('/qr')
    def qr():
        link = public_url()
        return render_template('platform/qr.html', link=link, qr=qr_data(link), business=store.business(tenant()))

    @bp.get('/qr.png')
    def qr_download():
        import qrcode
        out = io.BytesIO()
        qrcode.make(public_url()).save(out, format='PNG')
        return current_app.response_class(out.getvalue(), mimetype='image/png',
                                          headers={'Content-Disposition': 'attachment; filename=programa-qr.png'})

    @bp.get('/')
    def index():
        return render_template('platform/dashboard.html', stats=store.dashboard(tenant()),
                               business=store.business(tenant()))

    @bp.route('/program', methods=['GET', 'POST'])
    def program():
        if request.method == 'POST':
            store.save_program(tenant(), editor_data())
            if request.form.get('intent') == 'publish':
                had_cards = store.has_activity(tenant())
                store.publish(tenant())
                if config.environment == 'test':
                    sync.request_refresh(tenant())
                flash('Tarjeta publicada.' + (' Las tarjetas en curso terminan su ciclo con la meta anterior.'
                                              if had_cards else ''))
            else:
                flash('Borrador guardado. Publica para aplicarlo a las tarjetas.')
            return redirect(url_for('business.program'), 303)
        with store.repo.read() as db:
            status = dict(db.execute('SELECT * FROM programs WHERE business_id=?', (tenant(),)).fetchone())
        status['has_draft_changes'] = bool(status['published'] and validate_program(json.loads(status['draft']), strict=False) != validate_program(json.loads(status['published']), strict=False))
        return render_template('platform/editor.html', program=validate_program(store.program(tenant()), strict=False),
                               publication=status, share_url=public_url())

    @bp.post('/publish')
    def publish():
        store.publish(tenant())
        if config.environment == 'test':
            sync.request_refresh(tenant())
        flash('Tarjeta publicada.')
        return redirect(url_for('business.program'), 303)

    @bp.get('/customers')
    def customers():
        query = request.args.get('q', '').strip()[:100]
        try:
            page = max(1, int(request.args.get('page', 1)))
        except ValueError:
            page = 1
        with store.repo.read() as db:
            like = (query, query, query)
            where = 'business_id=? AND (instr(lower(name),lower(?))>0 OR instr(phone,?)>0 OR id=?)'
            total = db.execute(f'SELECT COUNT(*) FROM cards WHERE {where}', (tenant(), *like)).fetchone()[0]
            pages = max(1, (total + PAGE_SIZE - 1) // PAGE_SIZE)
            page = min(page, pages)
            cards = [dict(r) for r in db.execute(
                f'SELECT * FROM cards WHERE {where} ORDER BY created_at DESC LIMIT ? OFFSET ?',
                (tenant(), *like, PAGE_SIZE, (page - 1) * PAGE_SIZE))]
        return render_template('platform/customers.html', cards=cards, query=query, total=total,
                               everyone=store.card_count(tenant()), page=page, pages=pages)

    @bp.route('/customers/new', methods=['GET', 'POST'])
    def new_customer():
        """El comercio registra a un cliente en el mostrador; el cliente guarda su tarjeta desde su teléfono."""
        if request.method == 'POST':
            data = dict(request.form.to_dict(), consent='yes')
            cid, _ = store.enroll(tenant(), data)
            if config.environment == 'test':
                sync.request_sync(tenant(), cid)
            flash('Cliente registrado. Puede guardar su tarjeta con su teléfono y fecha de nacimiento.')
            return redirect(url_for('business.customer_detail', cid=cid), 303)
        return render_template('platform/customer_new.html', values={}, share_url=public_url())

    @bp.get('/scan')
    def scan():
        code = request.args.get('code', '').strip()[:128]
        card = None
        if code:
            try:
                card = store.card(tenant(), code)
            except PlatformError:
                flash('No encontramos esa tarjeta en tu negocio. Revisa el código o escanea de nuevo.')
                code = ''
        return render_template('platform/scan.html', card=card, code=code,
                               program=store.card_program(tenant(), code, card) if card else None,
                               rewards=store.earned_rewards(tenant(), code) if card else [],
                               history=store.history(tenant(), code)[:5] if card else [], operation_key=uid())

    @bp.post('/customers/<cid>/<action>')
    def movement(cid, action):
        if action == 'sync':
            sync.request_sync(tenant(), cid)
            flash('Comprobación de Wallet solicitada.')
            return redirect(url_for('business.customer_detail', cid=cid), 303)
        if action not in ('stamp', 'redeem'):
            abort(404)
        outcome = store.movement(tenant(), cid, action, g.user['id'],
                                 operation_key=request.form.get('operation_key'),
                                 reward_cycle=request.form.get('reward_cycle'))
        if config.environment == 'test':
            sync.request_sync(tenant(), cid)
        name = store.card(tenant(), cid)['name']
        if outcome == 'repeated':
            flash('Esa operación ya estaba registrada.')
        elif action == 'stamp':
            flash(f'Sello añadido a {name}.')
        else:
            flash(f'Recompensa entregada a {name}. Empieza una tarjeta nueva.')
        if request.form.get('back') == 'detail':
            return redirect(url_for('business.customer_detail', cid=cid), 303)
        return redirect(url_for('business.scan', code=cid), 303)

    @bp.get('/customers/<cid>')
    def customer_detail(cid):
        card = store.card(tenant(), cid)
        return render_template('platform/customer_detail.html', card=card,
                               history=store.history(tenant(), cid),
                               rewards=store.earned_rewards(tenant(), cid))

    @bp.post('/customers/<cid>/edit')
    def edit_customer(cid):
        data = request.form.to_dict()
        data['actor_id'] = g.user['id']
        store.update_customer(tenant(), cid, data)
        if config.environment == 'test':
            sync.request_sync(tenant(), cid)
        flash('Datos del cliente guardados.')
        return redirect(url_for('business.customer_detail', cid=cid), 303)

    @bp.route('/customers/<cid>/delete', methods=['GET', 'POST'])
    def delete_customer(cid):
        card = store.card(tenant(), cid)
        if request.method == 'POST':
            if request.form.get('confirm') != cid:
                raise PlatformError('Confirma la eliminación de este cliente.')
            queued = store.delete_customer(tenant(), cid, g.user['id'])
            if queued and config.environment == 'test':
                sync.request_revocations(tenant())
            flash('Cliente eliminado.')
            return redirect(url_for('business.customers'), 303)
        return render_template('platform/delete_customer.html', card=card)

    @bp.post('/wallet/retry')
    def retry_wallet():
        sync.request_refresh(tenant())
        sync.request_revocations(tenant())
        flash('Actualización de Google Wallet solicitada.')
        return redirect(url_for('business.settings'), 303)

    @bp.route('/messages', methods=['GET', 'POST'])
    def messages():
        """Segmento → lista editable → mensaje. «Enviar» prepara el envío; no hay proveedor conectado."""
        if request.method == 'POST':
            store.limit('messages:' + g.user['id'], 60)
            draft = messaging.prepare(tenant(), g.user['id'], request.form.get('segment'),
                                      request.form.get('option'), request.form.get('body'),
                                      request.form.getlist('cards'))
            result = messaging.send(tenant(), g.user['id'], draft)
            flash('Mensaje preparado para ' + str(len(request.form.getlist('cards'))) + ' clientes. ' + result['reason'])
            return redirect(url_for('business.messages'), 303)
        segment = request.args.get('segment', 'birthday')
        segment, params = messaging.normalize(segment, request.args.get('option'))
        members = messaging.members(tenant(), segment, params)
        option_name, choices = OPTIONS.get(segment, (None, ()))
        return render_template('platform/messages.html', segments=SEGMENTS, segment=segment, choices=choices,
                               option=params.get(option_name) if option_name else None, members=members,
                               history=messaging.history(tenant()), max_body=MAX_BODY)

    @bp.route('/settings', methods=['GET', 'POST'])
    def settings():
        with store.repo.read() as db:
            program_status = dict(db.execute('SELECT * FROM programs WHERE business_id=?', (tenant(),)).fetchone())
        return render_template('platform/settings.html', business=store.business(tenant()),
                               wallet=program_status, revocations=store.revocations(tenant()),
                               share_url=public_url())

    return bp
