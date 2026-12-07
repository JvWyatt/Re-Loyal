# Registro histórico: auditoría y preparación de Wallet (antes de la reorganización)

## Estado final: qué está verificado y qué no

| Nivel | Resultado |
|---|---|
| Configuración local | `.env` creado, Issuer ID configurado y JSON original localizado, sin renombrarlo |
| Credenciales | Carga local, clave RSA y coincidencia con proyecto `re-loyal-platform` verificadas |
| Pruebas locales | 84 aprobadas, 1 integración de emisión omitida; compilación y dependencias correctas |
| Google real: lectura | OAuth y GET de LoyaltyClass satisfactorios para el emisor `3388000000023206440` |
| Google real: escritura | No ejecutada; no se crearon clases ni objetos en esta auditoría |
| Guardado en Wallet | No ejecutado ni confirmado; requiere interacción de un usuario autorizado |
| Publicación pública | No habilitada según lo informado; no se ha solicitado ni es necesaria para probadores autorizados |

## Hallazgos iniciales

- Ya existían Flask, formulario completo, vista previa JavaScript, QR, validación,
  CSRF, CSP, servicios separados, API REST Loyalty, firma RS256, botón oficial,
  documentación y 47 tests satisfactorios. Se conservaron diseño y arquitectura.
- No existía `.env`. La ruta por defecto apuntaba a un nombre que no coincidía
  con el JSON real: `credentials/re-loyal-platform-dbd661cf59e0.json`.
- El JSON se pudo cargar y su clave RSA era válida. El archivo tenía permisos
  Linux `0664`, demasiado amplios para una clave privada.
- No había logo público configurado. `programLogo` es obligatorio en LoyaltyClass.
- La existencia del archivo no demostraba autorización OAuth/API: el diagnóstico
  web era deliberadamente local y no había un comando de comprobación de lectura.
- Reenviar un POST asignaba otro objeto; deshabilitar el botón en JavaScript no
  era suficiente para evitar duplicados. Firmar después del POST podía dejar un
  objeto creado aun cuando fallara la firma.
- No se verificaba el estado de aprobación de la clase ni el contenido de las
  respuestas de creación; los GET se enviaban con un cuerpo JSON innecesario.
- `requests` se importaba directamente pero solo se instalaba transitivamente.
- El diagnóstico de configuración admitía orígenes con rutas/credenciales y
  `PORT` inválido no tenía un error específico. CSRF no ASCII podía causar un error.

## Correcciones y completado

- `.env` privado configurado con Issuer ID y nombre original del JSON, conservando
  `GOOGLE_WALLET_MODE=demo` y `reloyal-demo`. El logo se deja vacío, no se inventa
  una URL ni se reutiliza una marca ajena.
- Permisos `0600` para JSON y `.env`; Git ignora también copias `.env.*` y claves
  `.pem`/`.key`, sin excluir `.env.example`.
- Cargador backend reutilizable: valida estructura service account y clave RSA
  de al menos 2048 bits. No muestra contenido, rutas privadas o excepciones internas.
- Comando `python app.py --check-wallet`: autenticación y consulta solo de lectura,
  sin emitir ni depender del logo. No implica que el emisor tenga escritura o
  publicación habilitadas.
- Formulario de emisión firmado, ligado a sesión/modo y con validez de una hora.
  Los IDs los genera el servidor. Reenvíos y pestañas se distinguen correctamente.
- GET de objeto antes de crear; reutilización solo si coincide con todos los datos
  relevantes. Ante 409 concurrente se recupera y valida; jamás se sobrescribe otro
  titular ni se crea un objeto alternativo silenciosamente.
- Firma JWT y límite de tamaño comprobados antes de crear recursos; enlace solo
  entregado tras confirmar los recursos.
- Verificación de clase aprobada y respuestas de Google, errores seguros de
  autenticación, permisos, cuotas, red, estado de clase, duplicados y firma.
- GET sin cuerpo JSON; dependencias directas declaradas; puerto y orígenes validados.
- No se añadieron base de datos, login, SaaS ni funcionalidades fuera del alcance.

## Configuración efectiva

```dotenv
GOOGLE_WALLET_ISSUER_ID=3388000000023206440
GOOGLE_WALLET_SERVICE_ACCOUNT_FILE=credentials/re-loyal-platform-dbd661cf59e0.json
GOOGLE_WALLET_CLASS_SUFFIX=reloyal-demo
GOOGLE_WALLET_MODE=demo
GOOGLE_WALLET_LOGO_URL=
GOOGLE_WALLET_ORIGINS=http://127.0.0.1:5000
PORT=5000
```

Merchant ID `BCR2DN6DZKZOLSYI` no sustituye al Issuer ID y no se necesita como
propiedad de LoyaltyClass/LoyaltyObject en este flujo. Tampoco es necesario añadir
el Project ID al payload de la tarjeta: procede del JSON para la autenticación.

## Pruebas ejecutadas

```bash
python -m pytest -q
python -m pip check
python -m compileall -q app.py config.py services tests
python app.py --check-wallet
```

Resultado: **84 passed, 1 skipped**, sin dependencias rotas ni errores de sintaxis.
La prueba omitida crea recursos reales y exige opt-in. Incluye identificadores
técnicos estables para evitar tarjetas nuevas innecesarias al reejecutarla.

Además se ejecutó el servidor Flask en un subproceso temporal y se verificaron
HTTP GET del formulario, POST DEMO y reenvío con mismo ID, recursos estáticos y
denegación de acceso HTTP a `.env` y JSON. El proceso temporal se detuvo al terminar.
Esto evita depender del gestor de shells en segundo plano que anteriormente
notificaba `Shell.NotFoundError`; no se declara que haya un servidor permanente activo.

La comprobación de Google hizo exclusivamente OAuth y un GET paginado de una clase
como máximo. No se imprimieron token OAuth, JWT, claves o cuerpos de Google.
La firma con la clave auténtica se verificó localmente: no equivale a guardar un pase.

## Iniciar y probar la primera tarjeta

1. Desde una terminal propia:

   Linux:
   ```bash
   cd re-loyal
   source .venv/bin/activate
   python app.py
   ```

   Windows, con dependencias instaladas:
   ```powershell
   cd re-loyal
   .\.venv\Scripts\python.exe app.py
   ```

2. Abre `http://127.0.0.1:5000` y prueba DEMO. No hay emisión ni botón ficticio.
3. Detén con `Ctrl+C`. En `.env`, configura una URL HTTPS pública de un logo propio
   en `GOOGLE_WALLET_LOGO_URL` y cambia `GOOGLE_WALLET_MODE=real`. El logo debe poder
   descargarse sin autenticación desde Google, no desde localhost ni una red privada.
4. En Google Wallet Console confirma que **la cuenta Google del consumidor**, no
   solo la cuenta de servicio, tenga rol Admin/Developer o esté añadida como cuenta
   de prueba del emisor. Usa esa misma cuenta al abrir el enlace.
5. Opcionalmente ejecuta `python app.py --check-wallet`: no crea tarjetas. Reinicia
   después `python app.py`; revisa que el modo sea REAL y la configuración esté lista.
6. Completa comercio, cliente, programa y recompensa; elige colores y meta. Pulsa
   una vez «Preparar tarjeta en Google Wallet». La clase se reutiliza para la misma
   configuración; se creará un objeto para este formulario si todavía no existe.
7. Si aparece «Enlace de Google Wallet generado», pulsa el botón oficial y completa
   el guardado con la cuenta autorizada. Google puede mostrar `[TEST ONLY]`.
8. Comprueba manualmente que la tarjeta aparezca en Google Wallet. RE-LOYAL no
   dispone de callbacks para confirmar este último paso. No declares éxito de guardado
   únicamente por recibir el enlace.

No abras un formulario nuevo solo para reintentar una respuesta de red: reenviar
el mismo conserva el objeto durante su validez. Un formulario nuevo representa una
tarjeta nueva. Sin `SECRET_KEY` estable, reiniciar invalida formularios abiertos.

## Pendientes y límites

- Falta configurar logo público y activar modo real para emitir. No se ha probado
  escritura, recuperación visual del logo por Google ni guardado con un consumidor.
- El color secundario es solo de la vista previa; Google no ofrece una propiedad
  equivalente de segundo color de fondo. Los sellos no se acumulan.
- Sin BD no se reconoce al mismo cliente entre formularios nuevos ni se conserva
  historial. No se revierten recursos creados si ocurre un fallo posterior.
- Un cambio de programa, colores o logo crea una nueva versión de clase. No se
  modifican retroactivamente pases ni clases revisadas manualmente en la consola.
- Publicación general: requiere el proceso manual de Google (perfil comercial y
  solicitud/revisión de acceso). No es un bloqueo para tus pruebas autorizadas y no
  se ha iniciado automáticamente.
- Windows nativo y dispositivos móviles reales no se han ejecutado en este Linux.

## Referencias oficiales contrastadas

- https://developers.google.com/wallet/reference/rest/v1/loyaltyclass
- https://developers.google.com/wallet/reference/rest/v1/loyaltyobject
- https://developers.google.com/wallet/reference/rest/v1/loyaltyclass/list
- https://developers.google.com/wallet/reference/rest/v1/Jwt
- https://developers.google.com/wallet/retail/loyalty-cards/use-cases/jwt
- https://developers.google.com/wallet/retail/loyalty-cards/test-and-go-live/request-publishing-access
