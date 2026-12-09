from flask import Blueprint, abort, current_app, flash, g, redirect, render_template, request, session, url_for
from domain.program import EnrollmentConflict, PlatformError

from services.card_art import render_card
from services.card_service import qr_data
from services.google_wallet import WalletError


def create_customer_blueprint(store, sync):
    bp = Blueprint('customer', __name__, url_prefix='/p/<slug>')

    def discard_stale_access(bid):
        key = 'card:' + bid
        if session.get(key):
            try:
                store.card(bid, session[key])
            except PlatformError:
                session.pop(key, None)
                session.pop('recovery:' + bid, None)
                return True
        return False

    def context(slug):
        business = store.business(slug=slug)
        g.customer_slug = slug
        program = store.program(business['id'], True)
        return business, program

    def current_card(business):
        return store.card(business['id'], session.get('card:' + business['id']))

    def attempt_sync(bid, cid):
        try:
            sync.request_sync(bid, cid)
        except WalletError:
            pass

    @bp.route('', methods=['GET', 'POST'])
    def enroll(slug):
        b, p = context(slug)
        key = 'card:' + b['id']
        discard_stale_access(b['id'])
        if request.method == 'POST':
            store.limit('enroll:' + (request.remote_addr or ''), 30)
            try:
                cid, recovery = store.enroll(b['id'], request.form, session.get(key))
            except PlatformError as error:
                return render_template('platform/enroll.html', business=b, program=p, slug=slug,
                                       existing=False, values=request.form, error=str(error)), 409 if isinstance(error, EnrollmentConflict) else 400
            session[key] = cid
            if recovery:
                session['recovery:' + b['id']] = recovery
            attempt_sync(b['id'], cid)
            return redirect(url_for('customer.card', slug=slug), 303)
        return render_template('platform/enroll.html', business=b, program=p, slug=slug,
                               existing=bool(session.get(key)))

    @bp.route('/recover', methods=['GET', 'POST'])
    def recover(slug):
        b, p = context(slug)
        if request.method == 'POST':
            store.limit('recover:' + (request.remote_addr or ''), 10)
            session['card:' + b['id']] = store.recover(b['id'], request.form.get('phone', ''),
                                                      request.form.get('recovery_code', ''))
            return redirect(url_for('customer.card', slug=slug), 303)
        return render_template('platform/recover.html', slug=slug, program=p)

    @bp.get('/card')
    def card(slug):
        b, p = context(slug)
        if discard_stale_access(b['id']):
            flash('Tu tarjeta anterior fue eliminada del local. Puedes registrarte de nuevo.')
            return redirect(url_for('customer.enroll', slug=slug))
        c = current_card(b)
        p = store.card_program(b['id'], c['id'], c)
        rewards = [reward for reward in store.earned_rewards(b['id'], c['id'])
                   if reward['status'] == 'pending']
        try:
            link = sync.link(b['id'], c['id'])
        except WalletError:
            link = None
        return render_template('platform/card.html', business=b, program=p, card=c, slug=slug,
                               qr=qr_data(c['id']), link=link, rewards=rewards,
                               stamp_preview=lambda balance, logo=None: url_for('customer.stamp_art', slug=slug, balance=balance),
                               recovery=session.get('recovery:' + b['id']))

    @bp.get('/rewards')
    def rewards(slug):
        b, p = context(slug)
        if discard_stale_access(b['id']):
            return redirect(url_for('customer.enroll', slug=slug))
        c = current_card(b)
        p = store.card_program(b['id'], c['id'], c)
        return render_template('platform/rewards.html', business=b, program=p, card=c, slug=slug,
                               rewards=store.earned_rewards(b['id'], c['id']))

    @bp.post('/wallet')
    def wallet(slug):
        b, _ = context(slug)
        store.limit('wallet:' + (request.remote_addr or ''), 20)
        c = current_card(b)
        attempt_sync(b['id'], c['id'])
        return redirect(url_for('customer.card', slug=slug), 303)

    @bp.get('/art/stamps/<int:balance>.png')
    def stamp_art(slug, balance):
        from services.card_art import render_progress_art
        b, _ = context(slug)
        if not session.get('card:' + b['id']):
            abort(404)
        c = current_card(b)
        p = store.card_program(b['id'], c['id'], c)
        if not p.get('stamps_enabled', True) or balance != c['stamps'] or not 0 <= balance <= c['goal']:
            abort(404)
        image = render_progress_art(p, balance, current_app.extensions['assets'], current_app.extensions['uploads'])
        return current_app.response_class(image, mimetype='image/png', headers={'Cache-Control': 'private, max-age=300'})

    @bp.get('/card.png')
    def download(slug):
        b, _ = context(slug)
        c = current_card(b)
        p = store.card_program(b['id'], c['id'], c)
        image = render_card(p, c['stamps'], current_app.extensions['assets'], current_app.extensions['uploads'], c)
        return current_app.response_class(image, mimetype='image/png',
                                         headers={'Content-Disposition': 'attachment; filename=mi-tarjeta.png'})

    @bp.post('/push/subscribe')
    def push_subscribe(slug):
        b, _ = context(slug)
        store.limit('push:' + (request.remote_addr or ''), 30)
        c = current_card(b)
        from services.push import PushCampaigns, readiness
        status = readiness(store.config)
        if not status['ready']:
            return {'ok': False, 'reason': status['reason']}, 400
        try:
            PushCampaigns(store).subscribe(b['id'], c['id'], request.form.get('subscription', ''))
        except PlatformError as error:
            return {'ok': False, 'reason': str(error)}, 400
        return {'ok': True}, {'Cache-Control': 'no-store'}

    @bp.post('/push/unsubscribe')
    def push_unsubscribe(slug):
        b, _ = context(slug)
        store.limit('push:' + (request.remote_addr or ''), 30)
        c = current_card(b)
        from services.push import PushCampaigns
        try:
            PushCampaigns(store).unsubscribe(b['id'], c['id'], request.form.get('endpoint', ''))
        except PlatformError as error:
            return {'ok': False, 'reason': str(error)}, 400
        return {'ok': True}, {'Cache-Control': 'no-store'}

    @bp.route('/profile', methods=['GET', 'POST'])
    def profile(slug):
        b, p = context(slug)
        c = current_card(b)
        if request.method == 'POST':
            data = request.form.to_dict()
            data['actor_id'] = 'self:' + c['id']
            store.update_customer(b['id'], c['id'], data)
            attempt_sync(b['id'], c['id'])
            return redirect(url_for('customer.card', slug=slug), 303)
        return render_template('platform/profile.html', program=p, card=c, slug=slug)

    return bp
