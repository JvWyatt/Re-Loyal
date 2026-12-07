"""Servidor local RE-LOYAL: python app.py."""
import hmac
import secrets
import argparse
from uuid import uuid4

from flask import Flask, render_template, request, session
from itsdangerous import BadData, URLSafeTimedSerializer

from config import Config
from services.card_service import ValidationError, identifiers, qr_data, validate
from services.google_wallet import GoogleWallet, WalletError


def create_app(config=None):
    config = config or Config()
    app = Flask(__name__)
    issuance_signer = URLSafeTimedSerializer(config.secret, salt='re-loyal-card-issuance')
    app.config.update(SECRET_KEY=config.secret, MAX_CONTENT_LENGTH=16384,
                      SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE='Strict')

    @app.after_request
    def security(response):
        response.headers['Cache-Control'] = 'no-store'
        response.headers['Referrer-Policy'] = 'no-referrer'
        response.headers['X-Content-Type-Options'] = 'nosniff'
        response.headers['Content-Security-Policy'] = (
            "default-src 'self'; img-src 'self' data:; style-src 'self'; "
            "script-src 'self'; connect-src 'self'; frame-ancestors 'none'; "
            "base-uri 'self'; form-action 'self'")
        return response

    @app.get('/')
    def index():
        session.setdefault('csrf', secrets.token_urlsafe(32))
        # No se acepta ningún identificador de cliente procedente del navegador.
        preview_id = str(uuid4())
        issuance = issuance_signer.dumps({'customer_id': preview_id, 'object_suffix': uuid4().hex,
                                         'csrf': session['csrf'], 'mode': config.mode})
        return render_template('index.html', diagnostic=config.diagnostic(),
                               preview_id=preview_id, qr=qr_data(preview_id), issuance=issuance)

    @app.post('/cards')
    def cards():
        token = request.form.get('csrf', '')
        if not session.get('csrf') or not hmac.compare_digest(token.encode(), session['csrf'].encode()):
            return render_template('result.html', error='Sesión inválida. Vuelve al formulario.',
                                   diagnostic=config.diagnostic()), 400
        try:
            try:
                attempt = issuance_signer.loads(request.form.get('issuance', ''), max_age=3600)
                if attempt['csrf'] != session['csrf'] or attempt['mode'] != config.mode:
                    raise BadData('Formulario ajeno a la sesión o modo')
            except BadData:
                raise ValidationError('Formulario inválido o caducado. Vuelve a abrir el formulario.') from None
            card = validate(request.form)
            ids = identifiers(card, config, customer_id=attempt['customer_id'],
                              object_suffix=attempt['object_suffix'])
            diagnostic = config.diagnostic()
            if config.mode not in ('demo', 'real'):
                raise WalletError('Modo inválido. Configura demo o real.')
            link = GoogleWallet(config).prepare(card, ids) if config.mode == 'real' else None
            return render_template('result.html', card=card, ids=ids, link=link,
                                   qr=qr_data(ids['customer_id']), diagnostic=diagnostic)
        except ValidationError as exc:
            return render_template('result.html', error=str(exc), diagnostic=config.diagnostic()), 400
        except WalletError as exc:
            return render_template('result.html', error=str(exc), diagnostic=config.diagnostic()), 502
        except Exception:
            # No registrar excepciones que pudieran contener respuestas, claves o JWT.
            return render_template('result.html', error='No se pudo preparar la tarjeta. Revisa la configuración.',
                                   diagnostic=config.diagnostic()), 500

    @app.errorhandler(413)
    def too_large(_error):
        return render_template('result.html', error='Formulario demasiado grande.',
                               diagnostic=config.diagnostic()), 413

    return app


def main(argv=None):
    parser = argparse.ArgumentParser(description='RE-LOYAL: servidor local o diagnóstico de Wallet.')
    parser.add_argument('--check-wallet', action='store_true',
                        help='Comprueba credenciales/OAuth y consulta clases sin crear tarjetas; funciona en demo.')
    args = parser.parse_args(argv)
    try:
        settings = Config()
        if args.check_wallet:
            GoogleWallet(settings).check_access()
            print('RE-LOYAL: credenciales cargadas; OAuth y consulta de LoyaltyClass correctos. '
                  'No se crearon recursos ni se verificó el guardado de tarjetas.')
            return 0
    except (ValueError, WalletError) as exc:
        print(str(exc))
        return 1
    print(f'RE-LOYAL · http://127.0.0.1:{settings.port} · modo {settings.mode.upper()}')
    create_app(settings).run(host='127.0.0.1', port=settings.port, debug=False)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
