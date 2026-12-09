from flask import Blueprint, flash, redirect, render_template, request, session, url_for

from web.platform import role


def create_admin(store):
    bp = Blueprint('admin', __name__, url_prefix='/admin')
    bp.before_request(role('admin')(lambda: None))

    @bp.route('/', methods=['GET', 'POST'])
    def index():
        session.pop('managed_business_id', None)
        if request.method == 'POST':
            store.create_business(request.form.get('name'), request.form.get('slug'),
                                  request.form.get('email'), request.form.get('password'))
            flash('Negocio creado. Comparte sus credenciales por un canal seguro.')
            return redirect(url_for('admin.index'), 303)
        return render_template('platform/admin.html', businesses=store.businesses())

    @bp.get('/activity')
    def activity():
        return render_template('platform/activity.html', items=store.activity(None, 100), scope='admin')

    @bp.post('/<bid>/manage')
    def manage(bid):
        store.business(bid)
        session['managed_business_id'] = bid
        return redirect(url_for('business.index'), 303)

    @bp.post('/<bid>')
    def edit(bid):
        store.edit_business(bid, request.form.get('name'), request.form.get('active') == 'yes',
                            request.form.get('email'), request.form.get('password'))
        flash('Negocio actualizado. Desactivar bloquea acceso y operaciones públicas.')
        return redirect(url_for('admin.index'), 303)

    return bp
