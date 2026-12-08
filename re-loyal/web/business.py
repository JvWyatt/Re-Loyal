import io
import warnings
import hashlib
import json
from itsdangerous import URLSafeTimedSerializer, BadSignature
from uuid import uuid4

from flask import Blueprint, abort, current_app, flash, g, redirect, render_template, request, url_for
from PIL import Image, ImageOps

from domain.program import PlatformError, validate_program
from services.card_service import qr_data
from services.google_wallet import WalletError
from services.platform_service import uid
from services.wallet_campaigns import SEGMENTS, STATUS, WalletCampaigns
from web.platform import role


def create_business_blueprint(store, sync, config):
    bp = Blueprint('business', __name__, url_prefix='/business')
    bp.before_request(role('business')(lambda: None))
    campaigns = WalletCampaigns(store)

    def signer():
        return URLSafeTimedSerializer(current_app.secret_key, salt='wallet-selection-v1')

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
        data['visible_fields'] = request.form.getlist('visible_fields')
        labels, values = request.form.getlist('field_label'), request.form.getlist('field_value')
        data['custom_fields'] = [{'label': label, 'value': value}
            for label, value in zip(labels, values) if label.strip() or value.strip()]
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
                        image = ImageOps.fit(image,(1032,336),method=Image.Resampling.LANCZOS)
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
                               selection_key=selection_key,
                               eligible=campaigns.eligible, campaigns=campaigns.history(tenant()))

    @bp.get('/scan')
    def scan():
        code = request.args.get('code', '').strip()[:128]
        card = store.card(tenant(), code) if code else None
        return render_template('platform/scan.html', card=card, code=code,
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
                               test=is_test, operation_key=request.form.get('operation_key'))
            try:
                if config.environment == 'test':
                    sync.request_sync(tenant(), cid)
            except WalletError:
                pass  # El movimiento ya está confirmado y el outbox permite reintento.
            flash('Cambios guardados en la tarjeta.')
        return redirect(url_for('business.scan', code=cid), 303)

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
