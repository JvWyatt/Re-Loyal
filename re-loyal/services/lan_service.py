"""Red local opt-in. No configura interfaces, firewall, túneles ni Google."""
import ipaddress
import socket


PRIVATE_NETWORKS = tuple(ipaddress.ip_network(net) for net in (
    '10.0.0.0/8', '172.16.0.0/12', '192.168.0.0/16'))


def private_ipv4(value):
    try:
        address = ipaddress.IPv4Address(value)
        return any(address in net for net in PRIVATE_NETWORKS)
    except (ValueError, TypeError):
        return False


def local_peer(value):
    try:
        return ipaddress.ip_address(value).is_loopback or private_ipv4(value)
    except (ValueError, TypeError):
        return False


def detect_lan_ip():
    candidates = []
    try:
        # UDP connect solo consulta el enrutamiento del SO: no se envía ningún paquete.
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.connect(('192.0.2.1', 9))
            candidates.append(sock.getsockname()[0])
    except OSError:
        pass
    try:
        candidates.extend(info[4][0] for info in socket.getaddrinfo(
            socket.gethostname(), None, socket.AF_INET))
    except OSError:
        pass
    for candidate in candidates:
        if private_ipv4(candidate):
            return candidate
    raise ValueError('No se detectó una IPv4 privada. Usa --lan-ip con la IP Wi-Fi de tu computadora.')
