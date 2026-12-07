import hashlib

from flask import Blueprint, redirect, render_template, request, session, url_for

from web.security import csrf_token


def create_auth(store):
    bp = Blueprint('auth', __name__)

    @bp.route('/login', methods=['GET', 'POST'])
    def login():
        if request.method == 'POST':
            account = store.login(request.form.get('email'), request.form.get('password'), request.remote_addr or '')
            session.clear()
            session['user_id'] = account['id']
            session['auth_tag'] = hashlib.sha256(account['password_hash'].encode()).hexdigest()
            csrf_token()
            return redirect(url_for('admin.index' if account['role'] == 'admin' else 'business.index'), 303)
        return render_template('platform/login.html')

    @bp.post('/logout')
    def logout():
        session.clear()
        return redirect(url_for('auth.login'), 303)

    return bp
