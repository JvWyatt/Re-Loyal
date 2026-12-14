"""Definición única de la navegación por tipo de usuario.

Solo decide qué enlaces se muestran: ocultar un destino nunca sustituye el control en el servidor.
"""

def _item(key, label, icon, href, *prefixes, exact=False):
    return {'key': key, 'label': label, 'icon': icon, 'href': href,
            'prefixes': prefixes or (href,), 'exact': exact}


def _active(item, path):
    if item['exact']:
        return path == item['href']
    return any(path == p.rstrip('/') or path.startswith(p.rstrip('/') + '/') or path == p for p in item['prefixes'])


def kind_of(user, managing=False):
    if not user:
        return None
    if user['role'] == 'admin' and not managing:
        return 'admin'
    return 'owner'


def structure(kind, slug=None):
    """Devuelve (principales, más). «Más» solo lista destinos que existen."""
    if kind == 'admin':
        return [_item('businesses', 'Negocios', 'building', '/admin/', exact=True),
                _item('activity', 'Actividad', 'activity', '/admin/activity')], []
    if kind == 'customer':
        base = f'/p/{slug}'
        return [_item('card', 'Mis tarjetas', 'card', f'{base}/card'),
                _item('rewards', 'Premios', 'gift', f'{base}/rewards'),
                _item('profile', 'Perfil', 'account', f'{base}/profile')], []
    return ([_item('home', 'Inicio', 'home', '/business/', exact=True),
             _item('customers', 'Clientes', 'people', '/business/customers'),
             _item('scan', 'Escanear', 'scan', '/business/scan'),
             _item('program', 'Tarjeta', 'card', '/business/program', '/business/qr'),
             _item('messages', 'Mensajes', 'megaphone', '/business/messages'),
             _item('settings', 'Negocio', 'settings', '/business/settings')], [])


def build(user, managing, path, slug=None, public_card=False):
    kind = 'customer' if public_card else kind_of(user, managing)
    if not kind:
        return None
    primary, more = structure(kind, slug)
    for item in primary + more:
        item['current'] = _active(item, path)
    return {'kind': kind, 'primary': primary, 'more': more,
            'more_current': any(i['current'] for i in more)}
