# RE-LOYAL

Plataforma de fidelización digital para comercios. Primera versión **local y experimental**, no un SaaS ni un sistema de gestión de clientes.

Permite configurar un programa, diseñar una tarjeta en tiempo real, generar identificadores y QR locales y, con credenciales autorizadas, crear **Loyalty Cards** en Google Wallet. No usa Generic Pass, React, Node.js, Docker ni base de datos.

**Esta instalación ya tiene `.env` configurado en DEMO** con el Issuer ID
`3388000000023206440` y la ruta original `credentials/re-loyal-platform-dbd661cf59e0.json`.
No sobrescribas ese `.env` con el ejemplo. La carga local de credenciales, firma RS256
y consulta real de solo lectura a Google se verificaron; **no se emitió ninguna tarjeta**.
Falta una URL HTTPS pública del logotipo para la primera emisión. Informe: `AUDIT.md`.

## Requisitos y tecnologías

- Python **3.10 o superior**; comprobado aquí con Python 3.14.
- Flask, Jinja2, HTML5, CSS3 y JavaScript vanilla.
- Google Wallet REST API v1; `google-auth[requests]` para OAuth 2.0.
- `PyJWT[crypto]` para RS256 y `python-dotenv` para configuración.
- `qrcode[pil]` para QR locales, sin servicios externos; `pytest` para pruebas.

Se utiliza la biblioteca oficial `google-auth` con `AuthorizedSession` sobre REST; no hace falta Google API Client adicional. Rangos compatibles en `requirements.txt`; resultados y versiones en `VERIFICATION.md`.

## Instalación en Linux

Instala Python, pip y soporte para entornos virtuales desde tu distribución. En Debian/Ubuntu:

```bash
sudo apt install python3 python3-venv python3-pip
cd re-loyal
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
cp .env.example .env
python app.py
```

## Instalación en Windows (PowerShell)

Instala Python desde https://www.python.org/downloads/windows/ y habilita **Add Python to PATH**.

```powershell
cd re-loyal
py -3 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
python app.py
```

Si PowerShell impide activar el entorno, ejecuta directamente `.\.venv\Scripts\python.exe -m pip install -r requirements.txt` y `.\.venv\Scripts\python.exe app.py`, sin cambiar políticas globales.

Abre **http://127.0.0.1:5000**. La dirección aparece en consola, el servidor escucha exclusivamente en loopback y debug está deshabilitado. Detén el proceso con `Ctrl+C`. Configura `PORT` para otro puerto y ajusta también los orígenes. Flask incorpora un servidor de desarrollo, no de producción.

## Modo DEMO local

El modo predeterminado es `GOOGLE_WALLET_MODE=demo`; funciona incluso sin `.env` ni credenciales.

1. Introduce comercio, descripción, cliente y recompensa.
2. Selecciona colores y una meta de 1 a 100 sellos.
3. Observa la vista previa y genera una tarjeta DEMO con identificadores del servidor.

**La interfaz DEMO no contacta con Google ni crea pases, JWT de Wallet o enlaces ficticios.** No aparece el botón de Wallet en resultados DEMO. El QR contiene un UUID asignado por el servidor al abrir el formulario y se conserva al generar o reenviar ese formulario. Un identificador de emisión firmado impide sustituirlo por IDs arbitrarios. Nunca codifica nombre, correo o teléfono.

Comercio y cliente admiten 80 caracteres; descripción 300; recompensa 200. Son obligatorios. Correo opcional, máximo 254: se valida, pero no se almacena ni se envía a Google. Los colores requieren `#RRGGBB` y los sellos un entero entre 1 y 100. Todo se valida en el servidor.

## Variables de `.env`

| Variable | Uso |
|---|---|
| `GOOGLE_WALLET_MODE` | `demo` o `real` |
| `GOOGLE_WALLET_ISSUER_ID` | ID numérico del emisor de Google |
| `GOOGLE_WALLET_SERVICE_ACCOUNT_FILE` | JSON privado; por defecto `credentials/google-wallet-service-account.json` |
| `GOOGLE_WALLET_CLASS_SUFFIX` | Prefijo estable `reloyal-demo`; 1–80 caracteres ASCII alfanuméricos, `.`, `_` o `-` |
| `GOOGLE_WALLET_LOGO_URL` | **Obligatoria en real**: imagen del comercio pública por HTTPS |
| `GOOGLE_WALLET_ORIGINS` | Orígenes separados por comas; inicialmente `http://127.0.0.1:5000` |
| `PORT` | Puerto, inicialmente `5000` |
| `SECRET_KEY` | Opcional: secreto Flask; si falta se genera uno efímero al arrancar |

Las rutas relativas del JSON se resuelven desde la carpeta del proyecto. Genera un secreto con `python -c "import secrets; print(secrets.token_hex(32))"`.

## Activar modo REAL: tareas manuales en Google

1. Crea un emisor en **Google Pay & Wallet Console** y obtén su Issuer ID.
2. Crea o selecciona un proyecto Google Cloud y habilita **Google Wallet API**.
3. Crea una cuenta de servicio y descarga una clave JSON, si las políticas de tu organización lo permiten.
4. Autoriza **el correo de esa cuenta de servicio** con permisos de desarrollador/escritura para tu emisor en la consola de Wallet. IAM de Cloud por sí solo no sustituye esta autorización.
5. Coloca el JSON en `credentials/` y configura su nombre real en `.env`; no es necesario renombrarlo. En esta instalación ya se usa `credentials/re-loyal-platform-dbd661cf59e0.json`. Si la carpeta no existe tras clonar, créala con `mkdir credentials`.
6. Configura una URL HTTPS pública del logotipo de tu comercio. Google exige `programLogo` para LoyaltyClass; no se sustituye por la marca RE-LOYAL ni por una imagen ajena.
7. Completa `.env`, selecciona `GOOGLE_WALLET_MODE=real` y reinicia.
8. Si el emisor sigue en **modo de demostración de Google**, agrega usuarios de prueba autorizados en su consola. No es el DEMO local de RE-LOYAL: en ese caso sí existen recursos API de prueba y Google puede añadir `[TEST ONLY]` a la tarjeta.
9. Para usuarios ajenos a los probadores, solicita acceso de publicación y completa las verificaciones exigidas por Google. También influyen país, disponibilidad de Wallet y cuenta del consumidor.

Si eliges `real` con configuración incompleta, formulario y vista previa siguen disponibles, pero la preparación muestra un error explícito; no se simula una emisión ni se degrada silenciosamente a DEMO. En `demo` nunca se usan credenciales aunque existan.

### Flujo real y enlace de Wallet

1. El servidor valida el formulario, CSRF y el identificador de emisión firmado, ligado a la sesión y al modo y válido durante una hora. Los IDs de cliente/objeto proceden de esa firma, no de campos arbitrarios del navegador.
2. Carga una cuenta de servicio con clave RSA y firma localmente el JWT **antes de crear recursos**, para detectar errores de firma sin dejar objetos huérfanos. El JWT es distinto del token OAuth e incluye `iss`, `aud=google`, `typ=savetowallet`, `iat`, `origins` y `payload.loyaltyObjects: [{"id": "..."}]`.
3. Autentica REST con OAuth 2.0 y scope `https://www.googleapis.com/auth/wallet_object.issuer`. Consulta primero el objeto: si ya existe y coincide con titular, clase, estado y QR, lo reutiliza sin crear otro. Si difiere, devuelve error sin modificarlo.
4. Consulta LoyaltyClass. Si no existe, la crea con `UNDER_REVIEW`, nombre, logo, color principal e información del programa. Maneja 409 de creación concurrente y verifica que Google devuelva la clase aprobada antes de crear objetos. Aprobación de clase y publicación del emisor son cosas distintas.
5. Crea LoyaltyObject `ACTIVE` con titular, clase y QR del UUID del cliente. Verifica la respuesta. Ante un 409 recupera el objeto y solo reutiliza datos coincidentes. No crea saldos ni acumula sellos.
6. Tras confirmar los recursos, entrega el enlace `https://pay.google.com/gp/v/save/JWT_FIRMADO` y el botón gráfico oficial local, sin modificaciones. El JWT jamás se registra en consola.
7. El usuario abre el enlace, inicia sesión en Google y completa el proceso. **Enlace generado no significa tarjeta agregada**: no hay callbacks ni confirmación de guardado en esta versión.

El diagnóstico solo verifica configuración y presencia del archivo: no afirma que el JSON sea válido ni que la cuenta esté autorizada. Estas comprobaciones ocurren durante la preparación. Los errores 401/403 distinguen autenticación y permisos. El rechazo de un usuario no autorizado en el modo demo del emisor ocurre en la página de Google y RE-LOYAL no puede observarlo sin callbacks.

### Comprobar conexión sin emitir tarjetas

```bash
python app.py --check-wallet
```

Este comando es una acción explícita de diagnóstico: carga el JSON, realiza OAuth y
ejecuta exclusivamente `GET loyaltyClass?issuerId=...&maxResults=1`. Funciona incluso
con la aplicación en DEMO y sin logo. No inicia Flask, no crea clases/objetos ni
muestra tokens, claves o contenido de Google. Código de salida 0 si la consulta
funciona, 1 si falla. No confirma acceso de escritura, publicación ni guardado final.

### Clases reutilizables sin base de datos

- Comercio: UUIDv5 estable derivado del nombre con `casefold` (y recorte de espacios en validación).
- Cliente: UUIDv4 nuevo por formulario, sin ficha persistente; un reenvío conserva el UUID.
- Objeto: `ISSUER_ID.UUIDv4`, distinto del ID del cliente.
- Clase: `ISSUER_ID.SUFIJO-UUID_COMERCIO-HUELLA_PROGRAMA`.

La huella SHA-256 incluye programa, colores y logo, nunca cliente o correo. La misma configuración reutiliza la clase incluso tras reiniciar. Cambiar el programa crea una versión nueva, sin alterar tarjetas anteriores. No se hacen PATCH innecesarios: los campos son inmutables para una misma huella. Si editas o rechazas una clase manualmente en Google, revisa su estado en la consola; no se repara automáticamente.

Dos comercios homónimos no se distinguen en este prototipo. Antes de un SaaS deben usarse IDs persistentes y autorizados. El color secundario solo afecta a la vista previa; no se inventa una propiedad de Google para él.

## Pruebas

```bash
python -m pytest -q
python -m pip check
python -m compileall -q app.py config.py services tests
```

Las pruebas ordinarias no llaman a Google. Utilizan claves RSA temporales, verifican firmas, validaciones, estabilidad de clases, UUID, QR, configuración, CSRF, escape HTML, DEMO sin API ni enlace, errores API/OAuth, duplicados y flujo real con transporte simulado. Esto último no acredita aceptación del pase en Google.

### Integración real opt-in

**Puede crear recursos reales de prueba y no los elimina.** Requiere `.env` en real y permisos del emisor. Usa un objeto técnico estable por versión del programa para no crear tarjetas repetidas al reejecutar. No imprime JWT ni abre enlaces automáticamente. Para verificar solo la conexión, usa `--check-wallet` en su lugar.

Linux:
```bash
RUN_WALLET_INTEGRATION=1 python -m pytest -m integration -v
```

Windows PowerShell:
```powershell
$env:RUN_WALLET_INTEGRATION="1"
python -m pytest -m integration -v
Remove-Item Env:RUN_WALLET_INTEGRATION
```

Sin opt-in se omite. Incluso pasando esta prueba, verifica manualmente el guardado con un usuario autorizado.

## Seguridad y fallos parciales

- `.env` y toda `credentials/` están ignorados por Git. El README de credenciales existe en la entrega local pero tampoco se versiona por esa exclusión.
- Claves privadas y OAuth solo se usan en el servidor. El JWT de guardado llega necesariamente al navegador como enlace; no contiene la clave privada, pero debe tratarse como confidencial.
- Cookies HttpOnly/SameSite Strict, CSRF, límite 16 KiB, escape Jinja, CSP, `no-store` y `no-referrer`.
- No se registran formularios, cuerpos de errores, JWT o claves; no se muestran rutas privadas ni trazas.
- Timeout de 20 segundos para REST y renovación OAuth; sin reintentos automáticos de creación.
- Un fallo después de crear un recurso puede dejarlo en Google. Reenviar **el mismo formulario firmado** conserva el objeto y recupera el existente si los datos coinciden. Abrir un formulario nuevo crea una tarjeta nueva. No hay transacción distribuida ni limpieza automática; un objeto distinto nunca se sobrescribe.
- Reiniciar sin `SECRET_KEY` estable invalida formularios abiertos: recarga antes de enviar. Para conservar formularios durante su hora de validez entre reinicios, configura un secreto estable y privado.
- Sin autenticación de operadores: no publiques esta versión en Internet ni uses datos ajenos sin consentimiento.

## Estructura completa del código

```text
re-loyal/
├── app.py
├── config.py
├── requirements.txt
├── pytest.ini
├── .env.example
├── .gitignore
├── README.md
├── VERIFICATION.md
├── AUDIT.md
├── services/
│   ├── __init__.py
│   ├── google_wallet.py
│   ├── jwt_service.py
│   └── card_service.py
├── templates/
│   ├── base.html
│   ├── index.html
│   ├── diagnostic.html
│   └── result.html
├── static/
│   ├── css/style.css
│   ├── js/app.js
│   └── images/
│       ├── README.md
│       └── add-to-wallet-button.png
├── credentials/
│   └── README.md
└── tests/
    ├── __init__.py
    ├── conftest.py
    ├── test_config.py
    ├── test_cli.py
    ├── test_cards.py
    ├── test_wallet.py
    └── test_wallet_integration.py
```

`diagnostic.html` evita duplicación; `conftest.py`, `pytest.ini` y la prueba opt-in separan infraestructura e integración. `.venv/`, cachés, `.env` y JSON privados son artefactos locales no versionados.

## Fuera de alcance y limitaciones

No hay base de datos, registro, login, panel multiempresa, gestión de clientes, compras, acumulación o canje, campañas, WhatsApp, Apple Wallet, pagos, POS, terminales ni NFC Smart Tap. No se envían correos ni se guarda historial. Los sellos de la vista previa son espacios ilustrativos, no un saldo. La UI de Wallet puede variar. No se ha certificado ejecución nativa en Windows desde este entorno Linux.

Configuración, presentación y servicios están separados para permitir evolución posterior sin construir ahora el SaaS.

## Documentación oficial consultada

- https://developers.google.com/wallet/retail/loyalty-cards
- https://developers.google.com/wallet/reference/rest/v1/loyaltyclass
- https://developers.google.com/wallet/reference/rest/v1/loyaltyobject
- https://developers.google.com/wallet/retail/loyalty-cards/web
- https://developers.google.com/wallet/retail/loyalty-cards/use-cases/jwt
- https://developers.google.com/wallet/retail/loyalty-cards/resources/brand-guidelines
- https://developers.google.com/wallet/reference/rest/v1/loyaltyclass/list
- https://developers.google.com/wallet/reference/rest/v1/Jwt
- https://developers.google.com/wallet/retail/loyalty-cards/test-and-go-live/request-publishing-access

Revisa siempre las políticas y consola de Google antes de una publicación real.
