"""Cada destino tiene una tarea; navegación por iconos sin perder nombres accesibles."""
from html.parser import HTMLParser

from tests.test_platform import platform, login, enroll


class Elements(HTMLParser):
    def __init__(self, html):
        super().__init__();self.nodes=[];self.feed(html)

    def handle_starttag(self, tag, attrs):
        self.nodes.append((tag,dict(attrs)))


def test_business_profile_is_the_logo_not_a_second_identity(platform):
    app,store,bid=platform;client=app.test_client();login(client)
    html=client.get('/business/').get_data(as_text=True)
    nodes=Elements(html).nodes
    button=next(attrs for tag,attrs in nodes if tag=='button' and 'data-menu-open' in attrs)
    assert 'business-avatar' in button['class']
    assert button['aria-label']=='Perfil de '+store.business(bid)['name']
    header=html.split('<header class="app-header">',1)[1].split('</header>',1)[0]
    assert header.count(store.program(bid)['logo'])==1
    assert 'Mi cuenta' not in header and 'business-identity' not in header
    dialog=html.split('<dialog',1)[1].split('</dialog>',1)[0]
    assert dialog.count('gol@reloyal.test')==1
    assert 'data-install' not in dialog and '/business/qr' not in dialog


def test_navigation_has_named_icons_and_one_place_for_sharing(platform):
    app,_,_=platform;client=app.test_client();login(client)
    html=client.get('/business/').get_data(as_text=True)
    nav=html.split('<nav class="app-navigation"',1)[1].split('</nav>',1)[0]
    links=[attrs for tag,attrs in Elements('<nav'+nav+'</nav>').nodes if tag=='a']
    primary=[a for a in links if 'aria-label' in a]
    assert [a['aria-label'] for a in primary]==['Inicio','Programas','Escanear','Clientes']
    assert all(a['title']==a['aria-label'] for a in primary)
    assert [a['title'] for a in links[4:]]==['Actividad','Promociones','Mensajes','Avisos de la app','Compartir','Equipo','Conexión']
    assert sum(a['href']=='/business/qr' for a in links)==1
    assert 'nav-footnote' not in html


def test_home_has_unique_aggregate_not_a_second_customer_list_or_editor(platform):
    app,store,bid=platform;store.publish(bid)
    cid,_=enroll(store,bid,name='Cliente no repetido')
    with store.repo.transaction() as db:
        db.execute('UPDATE cards SET stamps=goal-1 WHERE id=?',(cid,))
    client=app.test_client();login(client)
    html=client.get('/business/').get_data(as_text=True)
    main=html.split('<main',1)[1].split('</main>',1)[0]
    assert 'pulse-overview' in main and 'A un sello' in main
    assert 'Cliente no repetido' not in main and 'Últimas incorporaciones' not in main
    assert store.program(bid)['reward'] not in main
    assert '/business/program' not in main and '/business/qr' not in main and '/business/scan' not in main
    assert store.card(bid,cid)['stamps']==store.card(bid,cid)['goal']-1


def test_closed_cards_do_not_claim_zero_active_progress(platform):
    app,store,bid=platform;store.publish(bid);cid,_=enroll(store,bid)
    with store.repo.transaction() as db:db.execute('UPDATE cards SET stamps=goal,redeemed=1 WHERE id=?',(cid,))
    client=app.test_client();login(client)
    html=client.get('/business/').get_data(as_text=True)
    assert 'Sin tarjetas activas' in html and 'Con ciclo cerrado' in html


def test_sections_do_not_repeat_other_destinations_or_future_channels(platform):
    app,_,_=platform;client=app.test_client();login(client)
    for path in ('/business/program','/business/settings','/business/scan'):
        main=client.get(path).get_data(as_text=True).split('<main',1)[1].split('</main>',1)[0]
        assert '/business/qr' not in main
        assert 'WhatsApp' not in main and 'Apple Wallet' not in main
    clients=client.get('/business/customers').get_data(as_text=True)
    assert 'Mensajes anteriores' not in clients and 'WhatsApp futuro' not in clients
    assert '/business/messages' in clients and 'Ayuda con los filtros' in clients
    settings=client.get('/business/settings').get_data(as_text=True)
    assert 'Como una app' not in settings and 'No hay bajas de pases' not in settings
