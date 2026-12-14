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
from domain.program import progress_field
from services.wallet_design import class_payload, object_payload

BASE_URL = 'https://walletobjects.googleapis.com/walletobjects/v1'
SCOPE = 'https://www.googleapis.com/auth/wallet_object.issuer'


class WalletError(Exception):
    """Mensaje seguro para el usuario; nunca incluye el cuerpo de Google."""


class WalletMessageRejected(WalletError):
    """Rechazo definitivo de addMessage; no confundir con un timeout incierto."""


class WalletMessageUncertain(WalletError):
    """El POST de addMessage pudo haberse aplicado: comprobar con GET, nunca reenviar a ciegas."""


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

    def sync_program(self, class_id, program, logo):
        """Clase estable del tenant: crear o actualizar solo campos del programa."""
        _, credentials = self.load_credentials()
        body = class_payload(program, class_id, logo)
        with self.authorized_session(credentials) as session:
            resource = 'loyaltyClass/' + class_id
            response = self.request(session, 'GET', resource, allowed=(404,))
            if response.status_code == 404:
                response = self.request(session, 'POST', 'loyaltyClass', body, allowed=(409,))
                if response.status_code == 409:
                    response = self.request(session, 'GET', resource)
            else:
                actual = self.resource_data(response)
                if actual.get('id') != class_id:
                    raise WalletError('Clase inesperada. No se modificó.')
                fields = ('issuerName', 'programName')
                # Comparar solo los campos que poseemos; Google normaliza colores
                # y puede añadir metadatos a módulos e imágenes.
                changed = any(actual.get(k) != body[k] for k in fields)
                changed |= str(actual.get('hexBackgroundColor', '')).upper() != body['hexBackgroundColor'].upper()
                modules = actual.get('textModulesData') or []
                if not isinstance(modules, list) or any(not isinstance(m, dict) for m in modules):
                    raise WalletError('Google devolvió módulos inválidos. No se actualizó la clase.')
                changed |= [{k: m.get(k) for k in ('id', 'header', 'body')} for m in modules] != body['textModulesData']
                actual_logo = actual.get('programLogo') or {}
                if not isinstance(actual_logo, dict) or not isinstance(actual_logo.get('sourceUri', {}), dict):
                    raise WalletError('Google devolvió un logotipo inválido. No se actualizó la clase.')
                changed |= actual_logo.get('sourceUri', {}).get('uri') != logo
                changed |= actual.get('heroImage') != body['heroImage']
                changed |= actual.get('classTemplateInfo') != body['classTemplateInfo']
                if changed:
                    response = self.request(session, 'PATCH', resource, body)
            data = self.resource_data(response)
            if data.get('id') != class_id:
                raise WalletError('Clase inesperada. No se confirmó la publicación.')
            if str(data.get('reviewStatus', '')).replace('_', '').lower() != 'approved':
                raise WalletError('Clase pendiente de aprobación. Revisa Google Wallet Console y reintenta.')
            if str(data.get('hexBackgroundColor', '')).upper() != program['primary'].upper():
                raise WalletError('Google no confirmó el color publicado. Reintenta la actualización.')

    def sync_card(self, class_id, object_id, card, program, hero_url='', public_url=''):
        """PATCH idempotente del mismo objeto; hasUsers proviene exclusivamente de Google."""
        _, credentials = self.load_credentials()
        body = object_payload(program, card, class_id, object_id, public_url)
        if hero_url:
            body['heroImage'] = {'sourceUri': {'uri': hero_url}}
        with self.authorized_session(credentials) as session:
            resource = 'loyaltyObject/' + object_id
            response = self.request(session, 'GET', resource, allowed=(404,))
            if response.status_code == 404:
                response = self.request(session, 'POST', 'loyaltyObject', body, allowed=(409,))
                if response.status_code == 409:
                    response = self.request(session, 'GET', resource)
                else:
                    actual = self.resource_data(response)
                    self.verify_object(actual, body)
                    self.verify_native_balances(actual, card, program)
                    return actual.get('hasUsers') is True
            actual = self.resource_data(response)
            if 'validTimeInterval' not in body and actual.get('validTimeInterval'):
                body['validTimeInterval'] = None  # el programa pasó a ser indefinido: se retira la caducidad
            # El nombre es editable por el titular autenticado; identidad y QR no lo son.
            expected = dict(body, accountName=actual.get('accountName'))
            self.verify_object(actual, expected)
            # Actualizar el saldo es silencioso: no consumir avisos como efecto lateral.
            updated = self.resource_data(self.request(session, 'PATCH', resource, body))
            self.verify_object(updated, body)
            self.verify_native_balances(updated, card, program)
            return updated.get('hasUsers', actual.get('hasUsers', False)) is True

    def revoke(self, class_id, object_id, card_id):
        """Google no ofrece DELETE de LoyaltyObject: expirar y retirar datos del titular."""
        _, credentials = self.load_credentials()
        with self.authorized_session(credentials) as session:
            resource = 'loyaltyObject/' + object_id
            response = self.request(session, 'GET', resource, allowed=(404,))
            if response.status_code == 404:
                return
            actual = self.resource_data(response)
            if actual.get('id') != object_id or actual.get('classId') != class_id or actual.get('accountId') != card_id:
                raise WalletError('Identidad del pase no coincide. No se modificó otra tarjeta.')
            revoked = self.resource_data(self.request(session, 'PATCH', resource, {
                'state': 'EXPIRED', 'accountName': 'Tarjeta dada de baja',
                'loyaltyPoints': {'label': 'Sellos', 'balance': {'string': '0', 'int': None}},
                'secondaryLoyaltyPoints': None,
                'barcode': {'type': 'QR_CODE', 'value': 'revoked-' + card_id},
                'messages': [], 'heroImage': None, 'imageModulesData': [],
                'textModulesData': [{'id': 'status', 'header': 'Estado', 'body': 'Tarjeta eliminada del programa'}]}))
            if str(revoked.get('state', '')).lower() != 'expired':
                raise WalletError('Google no confirmó la baja. Permanece pendiente de reintento.')
            barcode = revoked.get('barcode') or {}
            if (revoked.get('id') != object_id or revoked.get('classId') != class_id
                    or revoked.get('accountName') != 'Tarjeta dada de baja'
                    or not isinstance(barcode, dict) or barcode.get('value') != 'revoked-' + card_id
                    or revoked.get('messages')):
                raise WalletError('Google no confirmó la retirada de los datos del pase. Reintenta la baja.')
            self.verify_balance(revoked, '0')

    @staticmethod
    def verify_native_balances(actual, card, program):
        GoogleWallet.verify_balance(actual, progress_field(program, card)[1])
        if actual.get('secondaryLoyaltyPoints') is not None:
            raise WalletError('Google conservó un indicador secundario que la vista principal ya no utiliza.')

    @staticmethod
    def verify_balance(actual, expected):
        points = actual.get('loyaltyPoints', {})
        balance = points.get('balance', {}) if isinstance(points, dict) else {}
        if not isinstance(balance, dict) or balance.get('string') != expected:
            raise WalletError('Google no confirmó el saldo de sellos. Reintenta la sincronización.')

    def message(self, class_id, object_id, card_id, message_id, header, body, *, reconcile=False,
                message_type='TEXT_AND_NOTIFY', owned_messages=(), text_fallback=True,
                legacy_prefixes=()):
        """`AddMessage` nativo sobre un único objeto (nunca sobre la clase, para no avisar a otros clientes).

        Devuelve 'accepted' (con aviso si `message_type` es TEXT_AND_NOTIFY), 'accepted_text' (Google
        agotó el cupo de avisos del pase y el mensaje se añadió como TEXT) o 'absent' (solo con
        `reconcile`: Google no lo tiene). Excepciones:
        - WalletMessageRejected: rechazo definitivo; no hay mensaje en el pase.
        - WalletMessageUncertain: el POST pudo llegar; comprobar con `reconcile`, nunca reenviar.
        - WalletError: fallo anterior al POST (red, cuota de la API); se puede reintentar.
        `owned_messages` (más antiguos primero) son mensajes propios que pueden retirarse si el pase
        alcanza el máximo de 10; los mensajes ajenos nunca se tocan.
        """
        _, credentials = self.load_credentials()
        posted = False
        try:
            with self.authorized_session(credentials) as session:
                resource = 'loyaltyObject/' + object_id
                actual = self.resource_data(self.request(session, 'GET', resource))
                expected = {'id': object_id, 'classId': class_id, 'accountId': card_id,
                            'accountName': actual.get('accountName'), 'state': 'ACTIVE',
                            'barcode': {'value': card_id}}
                self.verify_object(actual, expected)
                messages = actual.get('messages') or []
                if not isinstance(messages, list) or any(not isinstance(m, dict) for m in messages):
                    raise WalletError('Google devolvió mensajes inválidos.')
                existing = [m for m in messages if m.get('id') == message_id]
                if existing:
                    if any(m.get('header') != header or m.get('body') != body for m in existing):
                        raise WalletMessageRejected('ID de mensaje con contenido distinto. No se envió.')
                    return 'accepted'
                if reconcile:
                    return 'absent'  # Nunca reenviar un POST cuyo resultado se desconoce.
                if actual.get('hasUsers') is not True:
                    raise WalletMessageRejected('El pase no está guardado en una cuenta Google.')
                if message_type not in ('TEXT', 'TEXT_AND_NOTIFY'):
                    raise WalletMessageRejected('Tipo de mensaje no válido.')
                if len(messages) >= 10:
                    # Se libera sitio solo con mensajes propios, del más antiguo al más reciente.
                    owned = [(m['id'], m['header'], m['body']) for m in owned_messages if m['id'] != message_id]
                    kept = list(messages)
                    for key in owned:
                        if len(kept) < 10:
                            break
                        kept = [m for m in kept if (m.get('id'), m.get('header'), m.get('body')) != key]
                    if len(kept) >= 10:
                        raise WalletMessageRejected(
                            'El pase ya tiene diez mensajes y ninguno es retirable. No se eliminaron mensajes existentes.')
                    result = self.resource_data(self.request(session, 'PATCH', resource, {'messages': kept}))
                    if len(result.get('messages') or []) != len(kept):
                        raise WalletError('Limpieza de mensajes anteriores no confirmada; se reintentará.')
                kind = message_type
                while True:
                    posted = True
                    response = self.request(session, 'POST', resource + '/addMessage', {
                        'message': {'id': message_id, 'header': header, 'body': body, 'messageType': kind}},
                        allowed=(400, 401, 403, 404, 409, 429, 500, 502, 503, 504))
                    if response.status_code < 400:
                        break
                    detail = self.error_text(response)
                    if response.status_code >= 500:
                        raise WalletMessageUncertain('Google no confirmó el mensaje.')
                    posted = False  # Un rechazo explícito significa que no se añadió.
                    if kind == 'TEXT_AND_NOTIFY' and ('quota' in detail or response.status_code == 429):
                        if text_fallback:
                            kind = 'TEXT'  # Cupo de 3 avisos en 24 h agotado: el mensaje se añade sin aviso.
                            continue
                        raise WalletMessageRejected('Google agotó el cupo de avisos de este pase (3 cada 24 h).')
                    if response.status_code == 429:
                        raise WalletError('Google limitó las solicitudes; se reintentará.')
                    raise WalletMessageRejected(f'Google rechazó el mensaje (HTTP {response.status_code}).')
                result = self.resource_data(response).get('resource', {})
                returned = result.get('messages') or [] if isinstance(result, dict) else []
                if not isinstance(result, dict) or result.get('id') != object_id or not any(
                        isinstance(m, dict) and m.get('id') == message_id and m.get('body') == body
                        and m.get('header') == header for m in returned):
                    raise WalletMessageUncertain('Google no confirmó el mensaje.')
                outcome = 'accepted' if kind == message_type else 'accepted_text'
                if legacy_prefixes:
                    # Mensajes propios del sistema anterior (prefijo `reloyal-`): se retiran por su ID, no por antigüedad.
                    try:
                        self.remove_messages(class_id, object_id, card_id, (), prefixes=legacy_prefixes)
                    except WalletError:
                        pass  # el siguiente envío lo intenta de nuevo; el mensaje nuevo ya está aceptado
                return outcome
        except WalletMessageUncertain:
            raise
        except (WalletMessageRejected,):
            raise
        except WalletError as problem:
            if posted:
                raise WalletMessageUncertain(str(problem)) from None
            raise

    def remove_messages(self, class_id, object_id, card_id, ids, *, prefixes=()):
        """Retira del pase solo los mensajes con esos IDs propios (o prefijo propio heredado).

        Envía únicamente `{'messages': [...]}`: ningún campo permanente (módulos de texto, saldo,
        título, QR, imágenes) forma parte de la petición. Devuelve cuántos mensajes se retiraron.
        """
        _, credentials = self.load_credentials()
        with self.authorized_session(credentials) as session:
            resource = 'loyaltyObject/' + object_id
            response = self.request(session, 'GET', resource, allowed=(404,))
            if response.status_code == 404:
                return 0
            actual = self.resource_data(response)
            if (actual.get('id'), actual.get('classId'), actual.get('accountId')) != (object_id, class_id, card_id):
                raise WalletError('Identidad del pase no coincide. No se modificó ningún mensaje.')
            messages = actual.get('messages') or []
            if not isinstance(messages, list) or any(not isinstance(m, dict) for m in messages):
                raise WalletError('Google devolvió mensajes inválidos.')
            wanted = set(ids)
            kept = [m for m in messages if m.get('id') not in wanted
                    and not any(str(m.get('id', '')).startswith(prefix) for prefix in prefixes)]
            if len(kept) == len(messages):
                return 0
            result = self.resource_data(self.request(session, 'PATCH', resource, {'messages': kept}))
            returned = result.get('messages') or []
            if [m.get('id') for m in returned] != [m.get('id') for m in kept]:
                raise WalletError('Google no confirmó la retirada del mensaje; se reintentará.')
            return len(messages) - len(kept)

    @staticmethod
    def error_text(response):
        try:
            return json.dumps(response.json()).lower()
        except (ValueError, TypeError, AttributeError):
            return ''

    @staticmethod
    def verify_object(actual, expected):
        # Un reenvío puede reutilizar solo el mismo objeto: nunca editar otro titular/programa.
        fields = ('id', 'classId', 'accountId', 'accountName')
        # Google puede devolver los alias legacy documentados aun al insertar con ACTIVE.
        # Solo se normaliza el enum, nunca IDs, nombres ni el valor del QR.
        legacy_states = {'active': 'ACTIVE', 'inactive': 'INACTIVE',
                         'completed': 'COMPLETED', 'expired': 'EXPIRED'}
        def canonical_state(value):
            return legacy_states.get(value, value) if isinstance(value, str) else None
        barcode = actual.get('barcode', {})
        if (any(actual.get(k) != expected[k] for k in fields)
                or canonical_state(actual.get('state')) != canonical_state(expected['state'])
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
