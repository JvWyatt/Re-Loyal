# Registro histórico: verificaciones anteriores a la reorganización

## Corrección de enums Wallet y reorganización de interfaz

- Diagnóstico auténtico de solo lectura (OAuth + GET): se inspeccionaron dos objetos
  existentes, ambos con `state=active` y `barcode.type=qrCode`. No se registraron
  datos de titulares, IDs, claves o tokens; no hubo escrituras a Wallet.
- `active` y `ACTIVE` se reconocen como el mismo estado según el esquema oficial.
  Los conflictos de titular, clase, IDs, QR y estados inactivos se siguen rechazando.
- **147 pruebas locales aprobadas; 1 integración real excluida.** Incluyen creación,
  reenvío y conflicto concurrente con respuestas legacy simuladas, ausencia de
  escrituras ante otro titular y conservación del formulario/ID al reintentar.
- Interfaz comprobada en Chromium con viewports de 1440, 768, 390 y 320 píxeles:
  sin desbordamiento horizontal, etiquetas separadas de campos y campos de al
  menos 48 píxeles de alto. No sustituye una prueba en un teléfono físico.
- Recorrido DEMO comprobado en navegador: vista previa, error de validación,
  regreso al editor con datos conservados y resultado correcto sin enlaces Wallet.
- No se emitieron nuevas tarjetas, ni se modificaron clases, objetos o bases de
  datos de usuarios. La emisión/guardado final en Google no se repitió.

Las secciones siguientes conservan los resultados históricos de revisiones previas.

## Auditoría actual con credenciales disponibles

- **84 pruebas aprobadas y 1 integración de emisión omitida** (opt-in).
- Carga del JSON original y proyecto `re-loyal-platform`: correctos.
- Firma RS256 con la clave auténtica y verificación local con su clave pública:
  satisfactorias; ningún JWT ni clave impreso.
- **OAuth y consulta real de solo lectura a LoyaltyClass del emisor
  `3388000000023206440`: satisfactorios**, mediante `python app.py --check-wallet`.
- No se crearon clases, objetos o tarjetas ni se verificó el guardado en Wallet.
- `.env` creado y conservado en DEMO con el nombre original del JSON;
  permisos Linux de ambos archivos: `0600`. No se encontraron rutas privadas
  rastreadas por Git ni rutas `.env`/`credentials/` en el historial.
- Arranque del proceso `python app.py` comprobado en un puerto local temporal,
  con credenciales deliberadamente inexistentes: GET y POST DEMO HTTP 200,
  reenvío con el mismo ID, sin enlace de Wallet y recursos estáticos HTTP 200.
  El proceso de comprobación se detuvo al terminar; no se afirma que siga activo.
- `.env` y JSON inaccesibles por HTTP (404).
- `pip check` y `compileall`: satisfactorios.
- Pendiente para emitir: configurar `GOOGLE_WALLET_LOGO_URL`, cambiar a `real`
  y probar con un usuario Google Admin, Developer o autorizado como probador.
- No se solicitó acceso de publicación; no es necesario para esos probadores.

Detalles, cambios y pasos de primera emisión en `AUDIT.md`. La sección siguiente
es el registro histórico de la primera entrega, anterior a esta auditoría.

## Entorno y dependencias de la primera entrega

Linux, Python 3.14, entorno virtual local `re-loyal/.venv/`.

Dependencias principales instaladas: Flask 3.1.3, python-dotenv 1.2.4,
google-auth 2.63.3, PyJWT 2.15.1, cryptography 51.0.1, requests 2.34.2,
qrcode 8.2, Pillow 13.0.0 y pytest 9.2.0.

## Comprobaciones realizadas

- `python -m pytest -q`: **47 aprobadas, 1 omitida**. La omitida requiere
  `RUN_WALLET_INTEGRATION=1` y una configuración real autorizada.
- `python -m pip check`: sin dependencias rotas.
- `python -m compileall -q app.py config.py services tests`: sin errores.
- Arranque real del proceso con `python app.py`, sin `.env` ni credenciales,
  en `http://127.0.0.1:5000`.
- Navegador Chromium: carga de la pantalla, actualización de comercio y textos,
  cambio de objetivo a 10 sellos, diez espacios visibles, colores aplicados y QR
  PNG cargado. Sin errores de consola durante esta comprobación inicial.
- Envío real del formulario DEMO en navegador: respuesta «Tarjeta DEMO preparada»,
  QR definitivo cargado y **cero enlaces a Google Wallet**.
- Sin desbordamiento horizontal en el viewport de escritorio comprobado.
- Recursos de Google Wallet: botón oficial descargado como PNG local.
- Firma RS256 verificada con clave pública de una clave RSA temporal de prueba.
- Flujo REST validado con transporte simulado: crear/reutilizar clase, conflicto
  concurrente, crear objeto, duplicado, 401/403 y fallos de red/autenticación/firma.
- Respuestas comprobadas sin claves privadas, rutas de credenciales ni JWT en DEMO.
- `.env` y `credentials/` excluidos de Git.

## No comprobado / pendiente

- No se ha llamado a Google con credenciales reales ni confirmado el guardado
  de una tarjeta en una cuenta Google: faltan emisor, cuenta de servicio,
  permisos, logo público y usuarios autorizados.
- No se ha ejecutado Windows nativo ni un dispositivo móvil real.
  La interfaz incluye media queries, pero no se declara certificación móvil.
- No hay captura gráfica: el escritorio conectado no tenía una ventana visible
  para la herramienta de capturas. La comprobación de UI se hizo mediante DOM.
- La comprobación adicional en iframe no es válida como emulación móvil:
  la política `frame-ancestors 'none'` bloquea el encuadre por seguridad.

La integración está implementada, no sustituida por un placeholder; los tests
simulados y la firma local no equivalen a una certificación del servicio de Google.
