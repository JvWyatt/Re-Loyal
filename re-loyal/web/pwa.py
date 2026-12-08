"""Instalación PWA sin cachear sesiones, tarjetas ni operaciones privadas."""
import io
import re
from pathlib import Path
from flask import Blueprint, abort, current_app, send_from_directory, request
from PIL import Image, ImageOps


def register_pwa(app):
    bp = Blueprint('pwa', __name__)

    @bp.get('/manifest.webmanifest')
    def manifest():
        start = request.args.get('start','/')
        if start != '/' and not re.fullmatch(r'/p/[a-z0-9]+(?:-[a-z0-9]+)*/card',start):
            abort(400)
        payload = {'id': '/', 'name': 'RE-LOYAL · Tu comunidad', 'short_name': 'RE-LOYAL',
                'lang': 'es', 'start_url': start, 'scope': '/', 'display': 'standalone',
                'background_color': '#f4f6f2', 'theme_color': '#153f35',
                'description': 'Cada visita cuenta. Fidelización para tu negocio.',
                'icons': [{'src': f'/app-icon/{size}.png', 'sizes': f'{size}x{size}',
                           'type': 'image/png', 'purpose': 'any maskable'} for size in (192,512)]}
        return payload, {'Content-Type': 'application/manifest+json'}

    @bp.get('/app-icon/<int:size>.png')
    def icon(size):
        if size not in (192,512):
            abort(404)
        with Image.open(Path(app.static_folder)/'images/RL.png') as original:
            mark = ImageOps.contain(original.convert('RGBA'), (int(size*.68),int(size*.68)))
        canvas = Image.new('RGBA',(size,size),'white')
        canvas.alpha_composite(mark, ((size-mark.width)//2,(size-mark.height)//2))
        output = io.BytesIO();canvas.convert('RGB').save(output,'PNG',optimize=True)
        return current_app.response_class(output.getvalue(),mimetype='image/png')

    @bp.get('/service-worker.js')
    def worker():
        return app.response_class("""'use strict';
const CACHE = 'reloyal-public-"""+app.config['BUILD_ID']+"""';
self.addEventListener('install', event => {event.waitUntil(caches.open(CACHE).then(cache => cache.addAll(['/offline.html','/app-icon/192.png','/app-icon/512.png'])));});
self.addEventListener('message', event => {if(event.data==='ACTIVATE_UPDATE') self.skipWaiting();});
self.addEventListener('activate', event => {event.waitUntil(caches.keys().then(keys => Promise.all(keys.filter(k=>k.startsWith('reloyal-public-')&&k!==CACHE).map(k=>caches.delete(k)))).then(()=>self.clients.claim()));});
self.addEventListener('fetch', event => {
  if(event.request.method!=='GET'||event.request.mode!=='navigate') return;
  event.respondWith(fetch(event.request).catch(()=>caches.match('/offline.html')));
});
self.addEventListener('push', event => {
  let data={};
  try { data = event.data ? event.data.json() : {}; } catch (_) { data = {}; }
  const title = typeof data.title === 'string' && data.title ? data.title : 'RE-LOYAL';
  const options = {body: typeof data.body === 'string' ? data.body : '', tag: data.tag || 'reloyal',
    data: {url: typeof data.url === 'string' && data.url.startsWith('/') ? data.url : '/'}};
  event.waitUntil(self.registration.showNotification(title, options));
});
self.addEventListener('notificationclick', event => {
  event.notification.close();
  const target = (event.notification.data && event.notification.data.url) || '/';
  event.waitUntil(self.clients.matchAll({type:'window', includeUncontrolled:true}).then(list => {
    for (const client of list) { if ('focus' in client) { try { client.navigate(target); } catch (_) {} return client.focus(); } }
    if (self.clients.openWindow) return self.clients.openWindow(target);
    return undefined;
  }));
});
""",mimetype='application/javascript',headers={'Service-Worker-Allowed':'/'})

    @bp.get('/offline.html')
    def offline():
        return send_from_directory(app.static_folder,'offline.html')

    app.register_blueprint(bp)
