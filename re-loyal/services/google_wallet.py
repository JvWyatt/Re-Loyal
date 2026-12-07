"""Google Wallet REST v1: únicamente LoyaltyClass y LoyaltyObject."""
import json
import re
from contextlib import contextmanager

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from google.auth.exceptions import GoogleAuthError
from google.auth.transport.requests import AuthorizedSession
from google.oauth2 import service_account
from requests.exceptions import RequestException

from services.jwt_service import save_link

BASE_URL = 'https://walletobjects.googleapis.com/walletobjects/v1'
SCOPE = 'https://www.googleapis.com/auth/wallet_object.issuer'


class WalletError(Exception):
    """Mensaje seguro para el usuario; nunca incluye el cuerpo de Google."""


def payloads(card, ids, config):
    loyalty_class = {
        'id': ids['class_id'], 'issuerName': card['business'],
        'programName': card['business'], 'reviewStatus': 'UNDER_REVIEW',
        'programLogo': {'sourceUri': {'uri': config.logo}, 'contentDescription': {
            'defaultValue': {'language': 'es', 'value': 'Logotipo de ' + card['business']}}},
        'hexBackgroundColor': card['primary'], 'accountNameLabel': 'Titular',
        'accountIdLabel': 'Identificador',
        'textModulesData': [
            {'id': 'program', 'header': 'Programa', 'body': card['description']},
            {'id': 'reward', 'header': 'Recompensa', 'body': card['reward']},
            {'id': 'goal', 'header': 'Objetivo', 'body': f"{card['stamps']} sellos. Sin acumulación en esta versión."}]}
    loyalty_object = {
        'id': ids['object_id'], 'classId': ids['class_id'], 'state': 'ACTIVE',
        'accountName': card['customer'], 'accountId': ids['customer_id'],
        'barcode': {'type': 'QR_CODE', 'value': ids['customer_id']}}
    return loyalty_class, loyalty_object


class GoogleWallet:
    def __init__(self, config):
        self.config = config

    @staticmethod
    def request(session, method, resource, body=None, allowed=()):
        options = {'timeout': 20}
        if body is not None:
            options['json'] = body
        response = session.request(method, f'{BASE_URL}/{resource}', **options)
        if response.status_code in allowed:
            return response
        if response.status_code == 401:
            raise WalletError('Error de autenticación con Google. Revisa la cuenta de servicio.')
        if response.status_code == 403:
            raise WalletError('Cuenta de servicio no autorizada. Revisa permisos del emisor y API habilitada.')
        if response.status_code == 429:
            raise WalletError('Google limitó las solicitudes. Espera antes de reenviar el mismo formulario.')
        if response.status_code == 409:
            raise WalletError('Objeto duplicado. Genera una nueva tarjeta; no se sobrescribió el objeto existente.')
        if not 200 <= response.status_code < 300:
            kind = 'LoyaltyClass' if resource.startswith('loyaltyClass') else 'LoyaltyObject'
            raise WalletError(f'Google rechazó la operación de {kind} (HTTP {response.status_code}). '
                              'Revisa la configuración y el estado del programa en la consola de Google.')
        return response

    @staticmethod
    def resource_data(response):
        try:
            data = response.json()
            if not isinstance(data, dict):
                raise ValueError
            return data
        except (ValueError, TypeError):
            raise WalletError('Google devolvió una respuesta inválida. No se confirmó la operación.') from None

    def load_credentials(self):
        """Carga y valida localmente; no renueva OAuth ni imprime datos privados."""
        try:
            with self.config.credentials_file.open(encoding='utf-8') as handle:
                account = json.load(handle)
            if not isinstance(account, dict) or account.get('type') != 'service_account':
                raise ValueError
            if not isinstance(account.get('client_email'), str) or '@' not in account['client_email']:
                raise ValueError
            key = serialization.load_pem_private_key(account['private_key'].encode(), password=None)
            if not isinstance(key, rsa.RSAPrivateKey) or key.key_size < 2048:
                raise ValueError
            # Fijar endpoints de confianza: no aceptar token_uri de un JSON arbitrario.
            account['token_uri'] = 'https://oauth2.googleapis.com/token'
            credentials = service_account.Credentials.from_service_account_info(account, scopes=[SCOPE])
            return account, credentials
        except (OSError, ValueError, KeyError, TypeError, AttributeError, GoogleAuthError):
            raise WalletError('No se pudieron cargar las credenciales de la cuenta de servicio. '
                              'Revisa el archivo configurado y que contenga una clave RSA válida.') from None

    @contextmanager
    def authorized_session(self, credentials):
        try:
            with AuthorizedSession(credentials, refresh_timeout=20) as session:
                yield session
        except GoogleAuthError:
            raise WalletError('Error de autenticación OAuth con Google. Revisa las credenciales.') from None
        except (RequestException, OSError):
            raise WalletError('No se pudo conectar con Google. Comprueba la conexión e inténtalo de nuevo.') from None

    def check_access(self):
        """Diagnóstico explícito de solo lectura, independiente del logo y del modo local."""
        if not re.fullmatch(r'[0-9]+', self.config.issuer):
            raise WalletError('Issuer ID pendiente o inválido.')
        _, credentials = self.load_credentials()
        with self.authorized_session(credentials) as session:
            response = self.request(session, 'GET',
                                    f'loyaltyClass?issuerId={self.config.issuer}&maxResults=1')
            self.resource_data(response)
        return True

    @staticmethod
    def verify_object(actual, expected):
        # Un reenvío puede reutilizar solo el mismo objeto: nunca editar otro titular/programa.
        fields = ('id', 'classId', 'accountId', 'accountName', 'state')
        barcode = actual.get('barcode', {})
        if (any(actual.get(k) != expected[k] for k in fields)
                or not isinstance(barcode, dict)
                or barcode.get('value') != expected['barcode']['value']
                or barcode.get('type') not in ('QR_CODE', 'qrCode')):
            raise WalletError('Objeto duplicado con datos distintos. No se modificó la tarjeta existente. '
                              'Abre un formulario nuevo para otro cliente o programa.')

    def prepare(self, card, ids):
        diagnostic = self.config.diagnostic()
        if not diagnostic['ready']:
            raise WalletError('Integración no disponible. Completa la configuración del modo real. '
                              + ' '.join(diagnostic['issues']))
        account, credentials = self.load_credentials()
        loyalty_class, loyalty_object = payloads(card, ids, self.config)
        # Fallar antes de crear recursos si no se puede firmar o construir el enlace.
        try:
            link = save_link(account, ids['object_id'], self.config.origins)
        except Exception:
            raise WalletError('No se pudo firmar el enlace de Google Wallet. No se crearon recursos.') from None
        with self.authorized_session(credentials) as session:
            object_resource = 'loyaltyObject/' + ids['object_id']
            existing_object = self.request(session, 'GET', object_resource, allowed=(404,))
            if existing_object.status_code != 404:
                self.verify_object(self.resource_data(existing_object), loyalty_object)
                return link
            resource = 'loyaltyClass/' + ids['class_id']
            existing = self.request(session, 'GET', resource, allowed=(404,))
            if existing.status_code == 404:
                existing = self.request(session, 'POST', 'loyaltyClass', loyalty_class, allowed=(409,))
                if existing.status_code == 409:  # Otra solicitud creó la misma clase.
                    existing = self.request(session, 'GET', resource)
            class_data = self.resource_data(existing)
            status = str(class_data.get('reviewStatus', '')).replace('_', '').lower()
            if class_data.get('id') != ids['class_id']:
                raise WalletError('Google devolvió una LoyaltyClass inesperada. No se creó el objeto.')
            if status != 'approved':
                raise WalletError('La LoyaltyClass aún no está aprobada o fue rechazada. '
                                  'Revisa su estado en Google Wallet Console antes de reintentar. '
                                  'La aprobación de clase no es el acceso de publicación del emisor.')
            # Programa inmutable por huella: no sobrescribir campos ni estados de revisión.
            created = self.request(session, 'POST', 'loyaltyObject', loyalty_object, allowed=(409,))
            if created.status_code == 409:
                created = self.request(session, 'GET', object_resource)
            self.verify_object(self.resource_data(created), loyalty_object)
        return link
