"""Descarga de logos públicos: DNS fijado, TLS verificado, sin red privada ni proxies."""
import io
import ipaddress
import socket
import ssl
from urllib.parse import urljoin, urlparse

import urllib3
from PIL import Image


def public_image(uri):
    try:
        for _ in range(3):
            parsed = urlparse(uri)
            if (parsed.scheme != 'https' or not parsed.hostname or parsed.username or parsed.password
                    or parsed.port not in (None, 443)):
                return None
            addresses = list(dict.fromkeys(info[4][0] for info in socket.getaddrinfo(
                parsed.hostname, 443, type=socket.SOCK_STREAM)))
            if not addresses or any(not ipaddress.ip_address(address).is_global for address in addresses):
                return None
            # Conectar a la IP validada, no resolver el nombre de nuevo (DNS rebinding).
            pool = urllib3.HTTPSConnectionPool(addresses[0], 443, server_hostname=parsed.hostname,
                assert_hostname=parsed.hostname, ssl_context=ssl.create_default_context(),
                timeout=urllib3.Timeout(connect=4, read=6), retries=False)
            response = None
            try:
                path = parsed.path or '/'
                if parsed.query:
                    path += '?' + parsed.query
                response = pool.urlopen('GET', path, headers={'Host': parsed.hostname},
                                        redirect=False, preload_content=False)
                if response.status in (301, 302, 303, 307, 308):
                    uri = urljoin(uri, response.headers.get('Location', ''))
                    continue
                if response.status != 200:
                    return None
                raw = response.read(5 * 1024 * 1024 + 1, decode_content=True)
                if len(raw) > 5 * 1024 * 1024:
                    return None
                with Image.open(io.BytesIO(raw)) as image:
                    if image.format not in ('PNG', 'JPEG', 'WEBP') or image.width * image.height > 10000000:
                        return None
                    return image.convert('RGBA')
            finally:
                if response:
                    response.close()
                pool.close()
    except (ValueError, OSError, urllib3.exceptions.HTTPError, Image.DecompressionBombError):
        return None
    return None
