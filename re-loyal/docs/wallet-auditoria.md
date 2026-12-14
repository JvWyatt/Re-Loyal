# Auditoría de Google Wallet (histórico)

> La recuperación de tarjetas del cliente vigente (teléfono + fecha de nacimiento) está en [arquitectura.md](arquitectura.md#cliente-final-qr-y-recuperación). La sección 3 es un análisis anterior que no se implementó.

## 1. Tarjeta Google Wallet: lo encontrado y lo corregido

Fuente: documentación oficial de plantillas de lealtad (copia en `documentacion/`, apartado
«Default pass template» y «Card barcode»).

| Hallazgo | Causa | Corrección |
|---|---|---|
| El ID aparecía como campo adicional | La plantilla ponía `object.accountId` junto al titular (`twoItems`) | Fila con solo `object.accountName`; la clase ya no define `accountIdLabel` |
| El ID aparecía bajo el QR | Google muestra `barcode.alternateText`, o si falta `accountId`/valor del QR | `alternateText = 'Tarjeta de fidelización'`. El valor del QR y `accountId` no cambian |
| Los sellos no aparecían en la tarjeta real | (1) El `heroImage` solo se generaba si `PUBLIC_BASE_URL` era HTTPS e ignoraba `PUBLIC_ASSET_BASE_URL`; (2) tu `.env` no define ninguna de las dos, así que el hero salía siempre vacío | (1) Se usa `PUBLIC_ASSET_BASE_URL` y, si no, `PUBLIC_BASE_URL` en HTTPS. (2) **Pendiente de ti:** definir una URL HTTPS pública y estable |

**Por qué no se ven sellos hoy:** Google descarga el `heroImage` desde sus servidores, así que la
URL debe ser HTTPS y accesible desde internet. Con una IP local o sin dominio, el campo se envía
vacío a propósito. Un túnel temporal (`trycloudflare`) cambia de dirección en cada arranque y
rompe las imágenes ya enviadas: para producción hace falta un dominio estable.

**Para que se vea en Wallet real (lo que debes hacer):**
1. Poner en `.env`: `PUBLIC_ASSET_BASE_URL=https://tu-dominio` (sirve `/art` y `/media`).
2. **Publicar de nuevo el programa** (actualiza la clase con la plantilla nueva).
3. Dar un sello o pulsar «Comprobar o actualizar»: el objeto de cada tarjeta se actualiza (nueva
   `alternateText` y nuevo `heroImage`).
4. Comprobar en el teléfono. La imagen cambia en cada sello (URL por condiciones y saldo).

Las tarjetas ya guardadas no se actualizan hasta el paso 3; no hace falta que el cliente la añada otra vez.

**Limitaciones de Google (no se pueden evitar):** posición y tamaño del hero, orden de las
secciones y el cierre/escala de la imagen los decide Wallet. La imagen se recorta a su
proporción; las imágenes del tema se mantienen en 1032×812. Google puede cachear una URL; por
eso cada saldo tiene una URL propia.

**No verificado:** no se ha podido comprobar en un dispositivo real ni con Google real desde
este entorno. Faltan una URL HTTPS pública y un teléfono con la tarjeta guardada.

## 2. Qué no está implementado todavía (para que no se asuma)

- **Barra de progreso:** no existe como modalidad. Solo hay cartilla de sellos. Se propone
  generarla como imagen en el mismo `heroImage`, con el mismo mecanismo versionado.
- **Apple Wallet:** no hay diseñador ni integración. No hay registro de interés del consumidor.
- **Tarjeta web como diseñador:** ya no es un diseñador independiente; reutiliza el diseño del programa.

## 3. Recuperación de contraseña por correo (estrategia, sin implementar)

**Estado actual.** Las cuentas usan correo y contraseña con hash. Solo el administrador puede
cambiar una contraseña (Negocios → editar). El cliente final se recupera con teléfono + código
privado. No hay servidor de correo configurado.

**Estrategia recomendada (cabe en la arquitectura actual):**
- Servicio `mailer` genérico con `smtplib` de la biblioteca estándar. Configuración por entorno
  (`SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `MAIL_FROM`) y desactivado si faltan.
- Tabla nueva `password_resets` (migración v8): hash SHA-256 del token, usuario, caducidad de
  30 minutos, uso único. El token nunca se guarda en claro.
- Respuesta idéntica exista o no el correo (sin enumeración de cuentas), límite por IP y por
  cuenta con el mismo `limit()` que ya usa el login, y invalidar sesiones al cambiar la clave
  (el `auth_tag` ya se deriva del hash).
- Empleados: la recuperación la hace su propietario (ya existe «Nueva contraseña»).

**Proveedores (precios de oct-nov 2026, verifícalos antes de contratar):**

| Opción | Plan gratis | Notas |
|---|---|---|
| Brevo | 300 correos/día | SMTP incluido; pone «Sent with Brevo» en el plan gratis; requiere aprobación de la cuenta |
| Resend | 3.000/mes, 100/día | API muy simple; exige verificar un dominio propio |
| Amazon SES | Sin plan gratis permanente para cuentas nuevas | ~0,10 USD por 1.000 correos |
| Gmail SMTP | Contraseña de aplicación | Solo para pruebas; límites bajos |

Recomendación: Brevo por SMTP (sin cambiar de arquitectura ni dependencias). No se migra la
autenticación a un tercero. SMS de pago queda fuera.

Coste de implementarlo: una migración aditiva, un servicio de ~60 líneas, dos pantallas y pruebas.
No se ha implementado: requiere tu aprobación y un proveedor de correo.

## 4. Actualización v9 (fidelidad editor ↔ Wallet, progreso, Apple, datos de prueba)

**Plantilla de Google.** Una sola fila `twoItems` con titular y saldo; sin campo «Código». El
identificador sigue en el QR y en `accountId`; el texto bajo el QR es `alternateText`.
La vista previa del editor y la tarjeta web usan esa misma fila (primer elemento a la izquierda,
segundo a la derecha). «Orden de los campos» es una opción real de la plantilla, no decorativa.

**Tarjetas ya emitidas.** `programs.wallet_digest` guarda `MAPPER_VERSION:revisión` de lo último
enviado a Google. Si cambia la plantilla o se publica un diseño, el worker actualiza la clase y
vuelve a sincronizar todos los objetos existentes: no hay que emitirlas otra vez. Mientras no haya
URL HTTPS pública el worker no llama a Google (las imágenes lo exigen), por lo que la corrección
llega cuando se configure `PUBLIC_ASSET_BASE_URL`.

**Imagen de progreso (`heroImage`).** Cartilla de sellos o barra, con el icono elegido o el logotipo.
La URL lleva `?r=<revisión>` para que Google no sirva una copia antigua cuando cambia el diseño, y
se genera con el diseño vigente (antes usaba una copia congelada y los cambios de color/icono no
llegaban). Tamaños: Google cartilla 1032×812, barra 1032×336; Apple 1125×294.

**Iconos.** Búsqueda en [Iconify](https://iconify.design) (API gratuita, iconos abiertos) a través del
servidor: solo se envía el texto buscado. El icono se rasteriza en el navegador y se sube como imagen del negocio.

**Apple Wallet.** `services/apple_wallet.py` genera el `pass.json` (`storeCard`) y la vista previa
sigue el formato PassKit (logo + texto, campo de cabecera, franja, campos secundarios/auxiliares,
QR con texto, reverso con detalles). `/p/<slug>/apple.pkpass` responde 503 y el botón del editor está
deshabilitado. Para habilitarlo faltan: Pass Type ID, Team ID, certificado de pase, su clave y el
certificado WWDR (`APPLE_*`), y completar `build_pkpass` (firma y empaquetado). No hay registro de interés.

**Tarjeta web.** Ya no tiene diseñador: reutiliza el diseño de Google (colores, logo, progreso, campos).

**Datos de demostración.** `python app.py --restore-demo` ([demo.md](demo.md)). Los clientes de demostración llevan `cards.test_batch='demo'` y nunca se sincronizan con Google.

## 5. Actualización v10 (progreso, código bajo el QR y causa de los sellos ausentes)

**Causa de que Google no mostrara sellos (error de implementación):** el programa publicado tenía
`stamps_enabled = False`. El botón «Usar imagen promocional» desactivaba los sellos al pulsarlo, aunque
se cancelara el selector; la vista de Apple no dependía de ese interruptor. Ya solo se desactivan al
subir una imagen, y el editor avisa cuando están desactivados. Se comprobó leyendo el objeto real en
Google: `heroImage` ausente. Además, sin URL HTTPS pública no se puede enviar ninguna imagen.

- Progreso: campo de texto (`balance.string`), «Sellos 0/7» o «Completado 0 %»; el entero 0 se perdía al serializar.
  «Completado» tiene 10 caracteres y Google recomienda hasta 9 para esa etiqueta: puede recortarse en pantallas pequeñas.
- Más de 10 sellos usa automáticamente la barra segmentada.
- Distribución fija: titular a la izquierda, progreso a la derecha (Google `twoItems`; Apple fila secundaria).
- Bajo el QR: `alternateText`/`altText` = contenido exacto del QR (32 caracteres).
- Imagen: Google 1032×812 (guía actual), Apple `storeCard` 1125×432. Generada bajo demanda y guardada en
  `art-cache/` por diseño+estado, compartida entre tarjetas; URL versionada `?r=revisión-mapper`.

## 6. Actualización v11 (cartilla, sello final, premio como título)

- Cada espacio de la cartilla llena su círculo (vacío en gris, completado con la imagen). Las fotos y logos
  redondos se recortan sin deformarse; los iconos de un color se pintan sobre un disco lleno con el tono de la tarjeta.
- Cartilla: de 1 a 8 sellos (validado en servidor y editor). Más de 8, solo barra. Programas guardados
  antes con más de 8 pasan a barra sin bloquear el editor.
- Sello final especial opcional (`final_special`, `final_icon`; sin imagen propia usa una estrella), con anillo dorado.
- Imagen del sello: logotipo por defecto, icono (20 incluidos en `static/vendor/sellos/`, más búsqueda en
  Iconify con caché local) o imagen subida.
- El título grande de la tarjeta es el premio (`LoyaltyClass.programName`). Es un campo de la **clase**: las
  tarjetas que terminan un ciclo con condiciones anteriores muestran en Google el premio vigente (la
  entrega en el sistema respeta el suyo). Máximo 20 caracteres (`MAX_REWARD`) para que quepa en una línea;
  Google no permite cambiar el tamaño de letra.
- Retirados el interruptor «Sellos gráficos» y la imagen promocional que sustituía al progreso.

## 7. Retirado en la versión 1

El laboratorio de pruebas del administrador, el centro de pruebas públicas y los mensajes escritos en la tarjeta
(`addMessage`) se eliminaron del producto. Los mensajes del comercio tienen estructura propia
([arquitectura.md](arquitectura.md#mensajes)) y no modifican la tarjeta de Google Wallet.
