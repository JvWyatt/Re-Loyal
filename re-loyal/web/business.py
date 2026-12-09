import io
import warnings
import hashlib
import json
from itsdangerous import URLSafeTimedSerializer, BadSignature
from uuid import uuid4

from flask import Blueprint, abort, current_app, flash, g, redirect, render_template, request, url_for
from PIL import Image, ImageOps

from domain.program import PlatformError, text, validate_program
from services.card_service import qr_data
from services.google_wallet import WalletError
from services.loyalty_programs import economic
from services.platform_service import uid
from services.push import PushCampaigns, readiness as push_readiness
from services.wallet_campaigns import SEGMENTS, STATUS, WalletCampaigns
from web.navigation import STAFF_ENDPOINTS
from web.platform import role


def create_business_blueprint(store, sync, config):
    bp = Blueprint('business', __name__, url_prefix='/business')
    bp.before_request(role('business')(lambda: None))
    campaigns = WalletCampaigns(store)
    push = PushCampaigns(store)

    def signer():
        return URLSafeTimedSerializer(current_app.secret_key, salt='wallet-selection-v1')

    def transition_signer():
        return URLSafeTimedSerializer(current_app.secret_key, salt='loyalty-transition-v1')

    def published_program():
        try:
            return store.program(tenant(), True)
        except PlatformError:
            return None

    def review_required(program):
        published = published_program()
        if not published or economic(validate_program(published)) == economic(validate_program(program)):
            return False
        return any(card['stamps'] or card['redeemed'] for card in store.cards(tenant()))

    def selection_snapshot():
        try:
            snapshot = signer().loads(request.form.get('selection_token', ''), max_age=3600)
        except BadSignature:
            raise PlatformError('La selección caducó. Vuelve a Clientes y selecciona de nuevo.') from None
        if snapshot['bid'] != tenant() or snapshot['actor'] != g.user['id']:
            raise PlatformError('Selección de otro local o cuenta.')
        criteria = snapshot['criteria']
        active = campaigns.criteria(tenant())
        if criteria['goal'] != active['goal'] or criteria['published'] != active['published']:
            raise PlatformError('El programa cambió. Selecciona de nuevo.')
        matches = campaigns.matching(tenant(), criteria)
        if campaigns.fingerprint(matches) != snapshot.get('matching_fingerprint'):
            raise PlatformError('La lista de clientes cambió. Vuelve a seleccionar en Clientes.')
        available = [c for c in matches if campaigns.eligible(c)]
        if campaigns.fingerprint(available) != snapshot['fingerprint']:
            raise PlatformError('Los destinatarios disponibles cambiaron. Vuelve a seleccionar en Clientes.')
        allowed = {c['id'] for c in matches}
        ready = {c['id'] for c in available}
        ids = set(request.form.getlist('cards'))
        excluded = set(request.form.getlist('excluded'))
        if not ids <= allowed or not excluded <= ready:
            raise PlatformError('Hay destinatarios fuera del filtro o del local.')
        if request.form.get('selection_mode') == 'all':
            ids = (ready - excluded) | ids
        return sorted(ids), snapshot['review_id']

    def tenant():
        return g.business_id

    @bp.before_request
    def context_guard():
        # Autorización de empleados en servidor: la navegación oculta, esto impide.
        if g.user and g.user.get('access') == 'staff' and request.endpoint not in STAFF_ENDPOINTS:
            abort(403)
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
        data['stamps_enabled'] = request.form.get('stamps_enabled') == 'yes'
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
            for key in ('logo','hero','reward_image'):
                if program.get(key,'').startswith('/media/') and not db.execute(
                    'SELECT 1 FROM media WHERE filename=? AND business_id=?', (program[key][7:],tenant())).fetchone():
                    raise PlatformError('La imagen no pertenece a tu negocio.')
        return render_template('platform/preview.html', program=program)

    @bp.get('/art/preview/<int:balance>.png')
    def stamp_preview_art(balance):
        from services.card_art import render_progress_art
        program = store.program(tenant())
        requested_logo = request.args.get('logo')
        if requested_logo:
            if requested_logo != program['logo']:
                abort(404)
            program = dict(program, logo=requested_logo)
        if not 0 <= balance <= program['goal']:
            abort(404)
        image = render_progress_art(program, balance, current_app.extensions['assets'],
                                    current_app.extensions['uploads'])
        return current_app.response_class(image, mimetype='image/png', headers={'Cache-Control': 'no-store'})

    @bp.get('/')
    def index():
        cards = store.cards(tenant())
        # Agregados de presentación: no cambian el saldo ni las reglas del programa.
        active = [card for card in cards if not card['redeemed']]
        pulse = dict(total=len(cards), active=len(active),
                     ready=sum(card['stamps'] >= card['goal'] for card in active),
                     near=sum(card['goal']-card['stamps'] == 1 for card in active),
                     completed=sum(bool(card['redeemed']) for card in cards),
                     progress=round(100*sum(min(card['stamps']/card['goal'],1) for card in active)/len(active)) if active else 0)
        return render_template('platform/dashboard.html', pulse=pulse, business=store.business(tenant()))

    @bp.route('/program', methods=['GET', 'POST'])
    def program():
        if request.method == 'POST':
            data = editor_data()
            store.save_program(tenant(), data)
            if request.form.get('intent') == 'publish':
                if review_required(store.program(tenant())):
                    flash('Revisa cómo afecta el cambio a las tarjetas en curso antes de publicar.')
                    return redirect(url_for('business.program_review'), 303)
                store.publish(tenant())
                if config.environment == 'test':
                    sync.request_refresh(tenant())
                flash('Cambios publicados. Los pases existentes conservan su QR y progreso.')
                return redirect(url_for('business.program'), 303)
            flash('Borrador guardado. Publica para aplicar los cambios a las tarjetas.')
            return redirect(url_for('business.program'), 303)
        with store.repo.read() as db:
            status = dict(db.execute('SELECT * FROM programs WHERE business_id=?', (tenant(),)).fetchone())
        status['has_draft_changes'] = bool(status['published'] and validate_program(json.loads(status['draft'])) != validate_program(json.loads(status['published'])))
        return render_template('platform/editor.html', program=validate_program(store.program(tenant())), publication=status)

    @bp.get('/program/review')
    def program_review():
        draft = store.program(tenant())
        if not review_required(draft):
            flash('No hay tarjetas en curso afectadas por el borrador.')
            return redirect(url_for('business.program'), 303)
        loyalty = store.loyalty()
        labels = {'finish': 'Terminar el ciclo con las condiciones originales',
                  'carry': 'Terminar y trasladar el avance al ciclo nuevo',
                  'reset': 'Reiniciar el ciclo con las condiciones nuevas'}
        reviews = []
        for policy, label in labels.items():
            rows, fingerprint = loyalty.impacts(tenant(), policy)
            token = transition_signer().dumps({'bid': tenant(), 'actor': g.user['id'],
                                               'policy': policy, 'expected': fingerprint,
                                               'operation': uid()})
            reviews.append({'policy': policy, 'label': label, 'rows': rows, 'token': token,
                            'affected': sum(row['old'] != row['new'] or row['old_goal'] != row['new_goal']
                                            for row in rows)})
        return render_template('platform/program_review.html', program=draft, reviews=reviews,
                               published=published_program())

    @bp.post('/program/apply')
    def program_apply():
        try:
            review = transition_signer().loads(request.form.get('review_token', ''), max_age=3600)
        except BadSignature:
            raise PlatformError('La revisión caducó. Vuelve a revisar el impacto.') from None
        if review['bid'] != tenant() or review['actor'] != g.user['id']:
            raise PlatformError('La revisión pertenece a otro local o cuenta.')
        if request.form.get('confirm') != 'yes':
            raise PlatformError('Confirma que revisaste el impacto antes de aplicar la transición.')
        store.loyalty().transition(tenant(), g.user['id'], review['policy'],
                                   request.form.get('reason', ''), review['expected'], review['operation'])
        if config.environment == 'test':
            sync.request_refresh(tenant())
        flash('Programa publicado con la transición revisada. Los derechos ganados quedaron protegidos.')
        return redirect(url_for('business.program'), 303)

    @bp.post('/publish')
    def publish():
        store.publish(tenant())
        if config.environment == 'test':
            sync.request_refresh(tenant())
        flash('Tarjeta publicada. Los clientes conservan sus sellos.')
        return redirect(url_for('business.qr'), 303)

    @bp.post('/upload')
    def upload():
        purpose = request.form.get('purpose','logo')
        if purpose not in ('logo','hero','reward_image'):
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
                    if purpose == 'hero':
                        image = ImageOps.fit(image,(1032,812),method=Image.Resampling.LANCZOS)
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

    @bp.get('/customers')
    def customers():
        query = request.args.get('q', '').strip()[:100]
        segment = request.args.get('comparison', 'eq')
        amount = request.args.get('amount', '')
        maximum = request.args.get('maximum', '')
        wallet = request.args.get('wallet', 'all')
        criteria = campaigns.criteria(tenant(), segment, amount, maximum, query, wallet)
        matches = campaigns.matching(tenant(), criteria)
        available = [c for c in matches if campaigns.eligible(c)]
        try:
            page = max(1, int(request.args.get('page', 1)))
        except ValueError:
            page = 1
        pages = max(1, (len(matches) + 24) // 25)
        page = min(page, pages)
        snapshot = dict(bid=tenant(), actor=g.user['id'], criteria=criteria,
                        fingerprint=campaigns.fingerprint(available),
                        matching_fingerprint=campaigns.fingerprint(matches), review_id=uid())
        # La clave estable conserva selección entre páginas; el nonce de revisión es independiente.
        selection_key = hashlib.sha256(json.dumps(
            {k: v for k, v in snapshot.items() if k != 'review_id'}, sort_keys=True).encode()).hexdigest()
        links = {p: url_for('business.customers', comparison=segment, amount=amount,
                            maximum=maximum, q=query, wallet=wallet, page=p) for p in range(1, pages + 1)}
        return render_template('platform/customers.html',
                               cards=matches[(page-1)*25:page*25], query=query,
                               segment=segment, amount=amount, segments=SEGMENTS, wallet=wallet,
                               maximum=maximum, goal=criteria['goal'], total=len(store.cards(tenant())),
                               published=criteria['published'],
                               matching=len(matches), available=len(available), page=page, pages=pages, links=links,
                               selection_token=signer().dumps(snapshot),
                               selection_key=selection_key, reset_operation=uid(),
                               eligible=campaigns.eligible, campaigns=campaigns.history(tenant()))

    @bp.get('/scan')
    def scan():
        code = request.args.get('code', '').strip()[:128]
        card = store.card(tenant(), code) if code else None
        return render_template('platform/scan.html', card=card, code=code,
                               program=store.card_program(tenant(), code, card) if card else None,
                               rewards=store.earned_rewards(tenant(), code) if code else [],
                               history=store.history(tenant(), code) if code else [], operation_key=uid(),
                               cycle_starts=store.cycle_starts(tenant(), code) if code else [])

    @bp.post('/customers/<cid>/<action>')
    def movement(cid, action):
        if action == 'sync':
            sync.request_sync(tenant(), cid)
            flash('Comprobación de Wallet solicitada. Revisa el estado; no confirma el guardado por el cliente.')
        else:
            if action == 'cycle':
                if request.form.get('confirm') != 'yes' and request.form.get('confirm_test') != 'yes':
                    raise PlatformError('Confirma el inicio del siguiente ciclo.')
                store.next_cycle(tenant(), cid, g.user['id'], request.form.get('cycle'),
                                 test=request.form.get('test') == 'yes')
            else:
                is_test = request.form.get('test') == 'yes'
                if is_test and request.form.get('confirm_test') != 'yes':
                    raise PlatformError('Confirma que es una operación de pruebas.')
                store.movement(tenant(), cid, action, g.user['id'], quantity=request.form.get('quantity', '1'),
                               test=is_test, operation_key=request.form.get('operation_key'),
                               reward_cycle=request.form.get('reward_cycle'))
            try:
                if config.environment == 'test':
                    sync.request_sync(tenant(), cid)
            except WalletError:
                pass  # El movimiento ya está confirmado y el outbox permite reintento.
            flash('Cambios guardados en la tarjeta.')
        return redirect(url_for('business.scan', code=cid), 303)

    @bp.get('/customers/<cid>')
    def customer_detail(cid):
        card = store.card(tenant(), cid)
        return render_template('platform/customer_detail.html', card=card,
                               history=store.history(tenant(), cid),
                               rewards=store.earned_rewards(tenant(), cid),
                               audit=store.customer_audit(tenant(), cid),
                               operation_key=uid())

    @bp.post('/customers/<cid>/edit')
    def edit_customer(cid):
        data = request.form.to_dict()
        data['actor_id'] = g.user['id']
        store.update_customer(tenant(), cid, data)
        if config.environment == 'test':
            sync.request_sync(tenant(), cid)
        flash('Datos del cliente actualizados.')
        return redirect(url_for('business.customer_detail', cid=cid), 303)

    @bp.route('/customers/<cid>/restart', methods=['GET', 'POST'])
    def restart_customer(cid):
        card = store.card(tenant(), cid)
        if request.method == 'POST':
            if request.form.get('confirm') != cid:
                raise PlatformError('Confirma el reinicio de este cliente.')
            store.loyalty().restart_card(tenant(), cid, g.user['id'],
                                         request.form.get('reason', ''), card['version'],
                                         request.form.get('operation_key') or uid())
            if config.environment == 'test':
                sync.request_sync(tenant(), cid)
            flash('Tarjeta reiniciada en un ciclo nuevo. El historial y los derechos anteriores quedaron archivados.')
            return redirect(url_for('business.customer_detail', cid=cid), 303)
        return render_template('platform/restart_customer.html', card=card, operation_key=uid())

    @bp.post('/customers/reset')
    def bulk_reset():
        ids = request.form.getlist('cards')[:200]
        if not ids:
            raise PlatformError('Selecciona al menos un cliente.')
        if request.form.get('confirm') != 'yes':
            raise PlatformError('Confirma el reinicio de los clientes seleccionados.')
        reason = request.form.get('reason', 'Reinicio masivo revisado')
        operation = text(request.form.get('operation_key') or uid(), 'Operación', 60)
        loyalty, done = store.loyalty(), 0
        for cid in dict.fromkeys(ids):
            try:
                card = store.card(tenant(), cid)
                if loyalty.restart_card(tenant(), cid, g.user['id'], reason, card['version'], operation + ':' + cid):
                    done += 1
            except PlatformError:
                continue
        flash(f'{done} tarjeta(s) reiniciadas. Revisa el historial de cada cliente.')
        return redirect(url_for('business.customers'), 303)

    @bp.route('/promotions', methods=['GET', 'POST'])
    def promotions():
        if request.method == 'POST':
            store.loyalty().schedule(tenant(), g.user['id'], request.form)
            flash('Promoción programada. Se aplicará al llegar la fecha, con la transición elegida.')
            return redirect(url_for('business.promotions'), 303)
        return render_template('platform/promotions.html', promotions=store.loyalty().promotions(tenant()),
                               published=published_program())

    @bp.post('/promotions/<pid>/finish')
    def finish_promotion(pid):
        store.loyalty().finish(tenant(), pid, g.user['id'])
        flash('Promoción finalizada y condiciones base restauradas cuando correspondía.')
        return redirect(url_for('business.promotions'), 303)

    @bp.route('/customers/<cid>/delete', methods=['GET', 'POST'])
    def delete_customer(cid):
        card = store.card(tenant(), cid)
        if request.method == 'POST':
            if request.form.get('confirm') != cid:
                raise PlatformError('Confirma la eliminación de este cliente.')
            queued = store.delete_customer(tenant(), cid, g.user['id'])
            if queued and config.environment == 'test':
                sync.request_revocations(tenant())
            flash('Cliente eliminado. Su teléfono puede registrarse de nuevo.' +
                  (' La baja de su pase se comprueba en Ajustes.' if queued else ''))
            return redirect(url_for('business.customers'), 303)
        return render_template('platform/delete_customer.html', card=card)

    @bp.post('/wallet/retry')
    def retry_wallet():
        sync.request_refresh(tenant())
        sync.request_revocations(tenant())
        return redirect(url_for('business.settings'), 303)

    @bp.get('/activity')
    def activity():
        return render_template('platform/activity.html', items=store.activity(tenant()), scope='business')

    @bp.route('/team', methods=['GET', 'POST'])
    def team():
        if request.method == 'POST':
            action = request.form.get('action')
            if action == 'add':
                store.add_staff(tenant(), request.form.get('email'), request.form.get('password'))
                flash('Empleado creado. Comparte su contraseña por un canal seguro.')
            elif action in ('enable', 'disable'):
                store.set_staff_active(tenant(), request.form.get('user'), action == 'enable')
                flash('Acceso actualizado.')
            elif action == 'password':
                store.reset_staff_password(tenant(), request.form.get('user'), request.form.get('password'))
                flash('Contraseña actualizada.')
            else:
                raise PlatformError('Acción no válida.')
            return redirect(url_for('business.team'), 303)
        return render_template('platform/team.html', staff=store.staff(tenant()))

    @bp.get('/rewards')
    def rewards():
        return redirect(url_for('business.customers', comparison='eq', amount=0))

    @bp.post('/customers/messages/review')
    def review_message():
        store.limit('campaign:' + g.user['id'], 20)
        ids, review_id = selection_snapshot()
        if not ids:
            raise PlatformError('Selecciona al menos un cliente.')
        header, body = campaigns.validate_message(request.form.get('header'), request.form.get('body'))
        cards = [store.card(tenant(), identity) for identity in ids]
        if config.mode != 'real' or any(not campaigns.eligible(card) for card in cards):
            return render_template('platform/message_preview.html', cards=cards, header=header, body=body,
                                   blockers=campaigns.blockers, ready=sum(campaigns.eligible(c) for c in cards))
        campaign = campaigns.prepare(tenant(), g.user['id'], ids,
                                     header, body, campaign_id=review_id,
                                     message_type=request.form.get('message_type','TEXT_AND_NOTIFY'))
        return redirect(url_for('business.message', campaign=campaign), 303)

    @bp.get('/customers/messages/<campaign>')
    def message(campaign):
        content, recipients = campaigns.campaign(tenant(), campaign)
        return render_template('platform/message.html', campaign=content, recipients=recipients, statuses=STATUS,
                               result=campaigns.summary(recipients))

    @bp.get('/customers/messages/<campaign>/status')
    def message_status(campaign):
        _, recipients = campaigns.campaign(tenant(), campaign)
        return campaigns.summary(recipients), {'Cache-Control': 'no-store'}

    @bp.get('/messages')
    def message_history():
        try:
            page = max(1,int(request.args.get('page',1)))
        except ValueError:
            page = 1
        with store.repo.read() as db:
            total = db.execute('SELECT COUNT(*) FROM wallet_campaigns WHERE business_id=?',(tenant(),)).fetchone()[0]
        pages = max(1,(total+19)//20);page=min(page,pages)
        return render_template('platform/message_history.html',campaigns=campaigns.history(tenant(),offset=(page-1)*20),page=page,pages=pages,total=total)

    @bp.post('/customers/messages/<campaign>/send')
    def send_message(campaign):
        if request.form.get('confirm') != 'yes':
            raise PlatformError('Revisa el mensaje y confirma antes de enviarlo.')
        campaigns.confirm(tenant(), g.user['id'], campaign, background=not current_app.testing)
        return redirect(url_for('business.message', campaign=campaign), 303)

    @bp.post('/customers/messages/<campaign>/<recipient>/check')
    def check_message(campaign, recipient):
        campaigns.request_reconcile(tenant(), campaign, recipient, g.user['id'])
        return redirect(url_for('business.message', campaign=campaign), 303)

    @bp.get('/push')
    def push_compose():
        from datetime import datetime, timedelta, timezone
        default = (datetime.now(timezone.utc) + timedelta(days=1)).strftime('%Y-%m-%dT%H:%M')
        return render_template('platform/push.html', recipients=push.recipients(tenant()),
                               readiness=push_readiness(config), default_expiry=default)

    @bp.post('/push/prepare')
    def push_prepare():
        readiness = push_readiness(config)
        if not readiness['ready']:
            raise PlatformError(readiness['reason'])
        store.limit('push-campaign:' + g.user['id'], 20)
        campaign = push.prepare(tenant(), g.user['id'], request.form.get('header'),
                                request.form.get('body'), request.form.get('expires_at'),
                                card_ids=request.form.getlist('cards') or None)
        return redirect(url_for('business.push_review', campaign=campaign), 303)

    @bp.get('/push/<campaign>')
    def push_review(campaign):
        content, deliveries = push.campaign(tenant(), campaign)
        summary = {}
        for delivery in deliveries:
            summary[delivery['recipient_status']] = summary.get(delivery['recipient_status'], 0) + 1
        return render_template('platform/push_review.html', campaign=content,
                               recipients=len({d['recipient_id'] for d in deliveries}), summary=summary,
                               ready=push_readiness(config)['ready'])

    @bp.post('/push/<campaign>/send')
    def push_send(campaign):
        if request.form.get('confirm') != 'yes':
            raise PlatformError('Revisa el aviso y confirma antes de enviarlo.')
        count = push.confirm(tenant(), g.user['id'], campaign)
        flash(f'Aviso en cola para {count} dispositivo(s). Se reintenta sin duplicar.')
        return redirect(url_for('business.push_review', campaign=campaign), 303)

    @bp.get('/push/<campaign>/status')
    def push_status(campaign):
        _, deliveries = push.campaign(tenant(), campaign)
        summary = {}
        for delivery in deliveries:
            summary[delivery['status']] = summary.get(delivery['status'], 0) + 1
        return {'pending': bool(summary.get('queued')), 'counts': summary}, {'Cache-Control': 'no-store'}

    @bp.route('/settings', methods=['GET', 'POST'])
    def settings():
        if request.method == 'POST':
            store.communications(tenant(), request.form.get('communications') == 'yes')
            flash('Preferencia de WhatsApp guardada. Este canal todavía no envía mensajes.')
            return redirect(url_for('business.settings'), 303)
        with store.repo.read() as db:
            program_status = dict(db.execute('SELECT * FROM programs WHERE business_id=?', (tenant(),)).fetchone())
        return render_template('platform/settings.html', business=store.business(tenant()),
                               notifications=store.notifications(tenant()), wallet=program_status,
                               revocations=store.revocations(tenant()))

    return bp
