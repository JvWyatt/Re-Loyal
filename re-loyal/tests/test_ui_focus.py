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
    assert [a['aria-label'] for a in links]==['Inicio','Clientes','Escanear','Tarjeta','Mensajes','Negocio']
    assert all(a['title']==a['aria-label'] for a in links)
    assert 'nav-footnote' not in html and 'nav-extra' not in html


def test_home_is_a_small_aggregate_not_a_second_customer_list_or_editor(platform):
    app,store,bid=platform;store.publish(bid)
    cid,_=enroll(store,bid,name='Cliente cercano')
    with store.repo.transaction() as db:
        db.execute('UPDATE cards SET stamps=goal-1 WHERE id=?',(cid,))
    client=app.test_client();login(client)
    main=client.get('/business/').get_data(as_text=True).split('<main',1)[1].split('</main>',1)[0]
    assert 'stat-grid' in main and 'Sellos por día' in main and 'Cerca de su recompensa' in main
    assert 'Falta 1 sello' in main
    assert '<table' not in main and 'name="reward"' not in main
    assert main.count('class="stat ')+main.count('class="stat"')==4


def test_pages_avoid_empty_image_sources_and_have_one_primary_title(platform):
    app,_,_=platform;client=app.test_client();login(client)
    assert 'src=""' not in client.get('/business/program').get_data(as_text=True)
    scan=client.get('/business/scan').get_data(as_text=True)
    assert '<h1 class="sr-only">Escanear tarjeta</h1>' in scan
    for path in ('/business/','/business/customers','/business/messages','/business/settings'):
        html=client.get(path).get_data(as_text=True)
        assert html.count('<h1')==1, path


def test_shared_links_describe_themselves(platform):
    """La página que se comparte en WhatsApp debe describirse sola (vista previa del enlace)."""
    import re
    app,store,bid=platform;store.publish(bid)
    client=app.test_client()
    for path in ('/p/gol-dorado','/login'):
        html=client.get(path).get_data(as_text=True)
        description=re.search(r'<meta name="description" content="([^"]+)"',html)
        assert description and description.group(1).strip(), path
    description=re.search(r'<meta name="description" content="([^"]+)"',
                          client.get('/p/gol-dorado').get_data(as_text=True)).group(1)
    assert store.business(bid)['name'] in description


def test_sections_do_not_repeat_other_destinations_or_future_channels(platform):
    app,_,_=platform;client=app.test_client();login(client)
    for path in ('/business/settings','/business/scan','/business/customers'):
        main=client.get(path).get_data(as_text=True).split('<main',1)[1].split('</main>',1)[0]
        assert '/business/qr' not in main
        assert 'Apple Wallet' not in main
    settings=client.get('/business/settings').get_data(as_text=True)
    assert 'WhatsApp' not in settings and 'Promociones' not in settings
    messages=client.get('/business/messages').get_data(as_text=True)
    assert 'necesita Google Wallet real' in messages   # el canal futuro se declara sin simular envíos
