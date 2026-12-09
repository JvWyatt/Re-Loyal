# RE-LOYAL

> **Referencia principal:** [README de la raíz](../README.md). Para instalación, configuración y ejecución prevalece ese documento. [Rediseño, Wallet y PWA](docs/redisenio-producto.md). La auditoría y verificaciones anteriores son antecedentes, no procedimientos alternativos de arranque.

Plataforma de fidelización para locales: Flask/Jinja, SQLite y JavaScript sin framework. Administrador, negocio y cliente comparten una aplicación con permisos e identidad separados. Logo oficial `RL.png` servido sin modificaciones junto al nombre **RE-LOYAL**.

## Iniciar en la computadora

Desde `re-loyal/`:

```bash
source .venv/bin/activate           # Windows: .venv\Scripts\Activate.ps1
python -m pip install -r requirements.lock
python app.py                      # http://127.0.0.1:5000
```

Si es una instalación nueva: crea el entorno con `python3 -m venv .venv` y ejecuta **una sola vez** `python app.py --seed-demo`. Las cuentas del entorno existente ya están creadas; el seed no las reemplaza. No sobrescribas `.env` con el ejemplo.

| Cuenta ficticia | Correo | Contraseña |
|---|---|---|
| Administrador | `admin@reloyal.test` | `Admin-Demo-2026!` |
| Gol Dorado | `gol@reloyal.test` | `GolDorado-Demo-2026!` |

No usar estas claves públicas para desplegar. El servidor Flask es para desarrollo, no exposición a internet. `--port 5050` selecciona otro puerto sin editar `.env`.

## Recorrido principal

1. **Administrador → Locales:** crear/editar/activar cuentas. **Gestionar local** entra en su entorno sin compartir contraseña ni cambiar el rol del administrador. Cabecera y aviso identifican el local; **Volver a locales** sale del contexto. Los formularios están ligados al local para evitar guardar datos de una pestaña anterior en otro local.
2. **Programa:** [editor directo sobre la tarjeta](docs/editor-visual.md), sin formulario paralelo. Nombre y logo se editan en la cabecera, la meta en el saldo y los contenidos en la pestaña inferior **Detalles**. Herramientas laterales añaden texto, fecha, cantidad e imágenes; color y orden cambian inmediatamente. **Guardar borrador** no modifica pases; **Guardar y publicar** conserva la revisión de impacto económico. Google controla el renderizado final.
3. **Información visible:** recompensa, estado y sellos restantes vienen activados por defecto; descripción, condiciones y hasta tres textos propios son opcionales. No se puede modificar el saldo, titular ni QR desde esos textos. Google decide el encuadre/posición final.
4. **Compartir programa:** URL única, QR descargable y la misma URL para registro URI NDEF de NFC. No es Smart Tap.
5. **Cliente → `/p/gol-dorado`:** nombre, teléfono, correo opcional y condiciones. Sin casilla adicional de permiso Wallet: tener el pase guardado habilita los mensajes del negocio en ese canal. Tarjeta/QR propios y código privado de recuperación. El duplicado muestra el motivo en el formulario y permite recuperar, sin crear otro registro.
6. **Dar sellos:** buscar por código, cámara o foto del QR. Escanear identifica la tarjeta; **no otorga sellos sin confirmación del negocio**. Pertenencia al local, permisos, límite diario e idempotencia se validan en servidor.
7. **Meta completa:** recompensa disponible; no se aceptan sellos que excedan la meta ni mientras esté pendiente de canje. Confirmar entrega la registra una vez y el derecho ganado queda protegido aunque luego se edite el programa. **Comenzar nuevo ciclo** pone el saldo en cero después del canje, conservando historial, titular, QR e ID de objeto Wallet. El máximo diario se aplica también entre ciclos.
8. **Clientes:** comparaciones de sellos faltantes (Igual a, Mayor que, Menor que, Entre), recompensas pendientes y mensajes Google. Cada cliente tiene ficha con datos, correo opcional, historial, recompensas ganadas, auditoría, reinicio revisado y eliminación. La meta publicada aparece junto al filtro. La lista se convierte en fichas en móvil.

### Promociones y cambios de condiciones

El botón de promociones permite programar una meta/recompensa temporal (una vez o mensual) y finalizarla. Las promociones automáticas siempre conservan los ciclos con avance bajo sus condiciones originales. **Guardar y publicar** con tarjetas en curso exige revisar el impacto y elegir una transición explícita: terminar el ciclo con las condiciones originales (por defecto), trasladar el avance al ciclo nuevo o reiniciarlo. Las opciones `carry`/`reset` solo se aplican desde esa revisión manual con fingerprint vigente; la meta no cambia silenciosamente para tarjetas emitidas.

Cada cambio económico crea condiciones inmutables (`loyalty_terms`); los ciclos cerrados se archivan y las recompensas ganadas se guardan aparte (`earned_rewards`) para no desaparecer al editar el diseño o reiniciar. Wallet, la web y el PNG usan las condiciones del ciclo correspondiente. Cada premio pendiente se puede entregar en **Sellos y canje** por su ciclo exacto, sin marcar ni reiniciar el ciclo actual. Los reinicios individuales y masivos requieren revisión, motivo e idempotencia, y quedan auditados; nunca son un efecto secundario de guardar el editor. Las tarjetas sin avance adoptan las condiciones nuevas sin perder nada.

### Eliminar un cliente

Negocio y administrador en contexto del local pueden eliminarlo. Se borran tarjeta, movimientos, recompensas, consentimientos, eventos y asociaciones de notificaciones/campañas; las campañas compartidas permanecen para sus otros destinatarios. Se actualizan totales y se libera el teléfono inmediatamente. Registrarlo de nuevo crea **otro ID**, no recupera el pase eliminado ni acepta el código de recuperación anterior.

Si tenía objeto Google, una cola mínima sin nombre/teléfono conserva los IDs necesarios para expirar/redactar el pase. La baja se registra atómicamente y el worker intenta ese pase concreto; ante fallos queda pendiente con backoff. **Ajustes → Actualizar pendientes** solicita reintento del local. Google no ofrece DELETE de LoyaltyObject ni retirada forzosa del teléfono: el pase se marca `EXPIRED`, el QR viejo deja de identificar un cliente válido y la persona puede borrarlo de su Wallet. Un PNG guardado fuera de RE-LOYAL no puede borrarse remotamente; el servidor siempre valida el QR antes de un movimiento.

Las copias de seguridad son snapshots de recuperación y pueden contener datos anteriores; no se afirma borrado forense de backups o páginas SQLite.

## Pruebas rápidas de fidelización

```bash
python app.py --loyalty-tests
```

En **Dar sellos → Probar el ciclo** añade una cantidad personalizada y confirma. Queda auditada como prueba, nunca excede los sellos pendientes. El uso normal sigue siendo un sello por cliente/día (zona horaria del servidor). Nuevos ciclos normales no necesitan este flag.

## Teléfono y HTTPS

Los flags históricos `--lan-test`/`--lan-business` se conservan cubiertos por fixtures explícitas; **no son el arranque habitual**. Desarrollo usa Google real y rechaza ese modo HTTP/DEMO. El acceso móvil HTTPS y publicación de imágenes se resolverán en etapas posteriores; no se inicia un túnel ni se expone la aplicación automáticamente. No uses localhost de la computadora como dirección desde el teléfono.

### Cámara y foto

La cámara en vivo necesita **HTTPS o localhost**, permiso y cámara disponible. Usa BarcodeDetector si admite QR y ZXing local como alternativa (también navegadores sin BarcodeDetector). Se detiene al salir/ocultar la página, a los 45 s o al pulsar Detener. En HTTP LAN se puede usar el selector **Leer una foto del QR** (incluida captura del dispositivo cuando el navegador la ofrece) o pegar el código manual.

La foto se decodifica en el navegador, no se sube. El bundle ZXing 0.1.5 y su licencia están en `static/vendor/zxing/`; no depende de un CDN. La lectura de una descarga PNG y el paso hasta otorgar un sello se comprobaron en Chromium; cámara óptica/permisos en un teléfono físico siguen requiriendo una prueba en dispositivo.

## Google Wallet

```bash
python app.py --check-wallet       # OAuth + GET, solo lectura
python app.py --check-config       # Sin red ni DB
python app.py                      # Web + worker; desarrollo REAL
python app.py --sync-wallet        # Solo adopción explícita de hasta 25 históricos, con servicios detenidos
```

No alternes GOOGLE_WALLET_MODE: desarrollo/producción usan REAL; test conserva dobles explícitos. Publicar/inscribir/otorgar puede crear/actualizar pases mediante el worker: usa recursos autorizados de desarrollo. El Demo Mode del emisor Google es independiente y conserva sus restricciones. `--sync-wallet` no llama a Google por sí mismo, pero autoriza procesar los trabajos adoptados en el próximo arranque.

### Color y actualización de pases existentes

Se comprobó que Gol Dorado tenía un color distinto en borrador y publicado: `#BADA49` frente a `#183E37`. No era prueba de que Google ignorara la configuración. El nuevo botón guarda y publica el formulario en una operación. El API recibe y verifica **LoyaltyClass.hexBackgroundColor** y el logo; después actualiza los objetos existentes, sin cambiar IDs/QR/sellos. No se publicó automáticamente el borrador del local durante el desarrollo.

Las antiguas imágenes de sellos y el contraste secundario no se presentan como controles nativos. El editor admite logo, hero promocional de clase y recompensa en sus regiones oficiales; un hero no es un fondo detrás de textos. Con `PUBLIC_BASE_URL` HTTPS, cada objeto recibe un `heroImage` de progreso generado en `/art/terms/<condiciones>/<saldo>.png`, de **1032 × 812**, sin PII y con condiciones inmutables. Ese arte individual y el hero promocional compiten por la misma región: no se promete mostrar ambos a la vez. Sin HTTPS público no se anuncia disponibilidad remota de la imagen. Los archivos históricos no se eliminan y los campos nativos conservan restantes y premios aunque la imagen no cargue.

La clase propaga diseño general; los módulos individuales mantienen saldo/recompensa. Publicar sincroniza los pases existentes. Si hay un error externo, DB/web quedan correctas y el trabajo permanece pendiente, con reintento desde Ajustes o CLI. Google puede requerir aprobación de la clase y controla caché, disposición y propagación a dispositivos. **No hace falta volver a agregar el pase por cambiar color, logo o textos**, siempre que el mismo objeto siga válido.

Cambiar reglas no es lo mismo que cambiar diseño: meta, recompensa y condiciones económicas usan la revisión de impacto y las transiciones descritas arriba. Por defecto, un ciclo con avance conserva sus condiciones originales; trasladar o reiniciar exige una decisión explícita. Editar únicamente el diseño nunca reinicia el progreso ni altera los premios ya ganados.

### Estados y mensajes

`disabled`: DEMO; `pending`: requiere sincronización; `ready`: objeto preparado. **Guardado** solo si Google informa `hasUsers=true`; un enlace o un clic no lo confirma.

En **Clientes**, filtra por sellos faltantes → selecciona → redacta → revisa y confirma. **El único criterio de disponibilidad del destinatario es tener el pase guardado (`hasUsers`).** Ni `wallet_consent` ni `wallet_state` bloquean los mensajes. Los cuatro comparadores usan enteros entre cero y la meta publicada; Entre incluye extremos. Los filtros numéricos excluyen tarjetas ya canjeadas: cero identifica una recompensa pendiente, no una ya entregada. Limpiar muestra todas las tarjetas con su estado explícito.

Puedes combinarlo con **Google Wallet → Todos / Pase guardado / Guardado no confirmado**. Se usa la última confirmación `hasUsers` de Google, nunca el mero clic en Agregar; antes de enviar se vuelve a comprobar el objeto en Google. Quienes no tienen pase guardado no reciben mensajes Wallet y pueden separarse para una futura implementación WhatsApp, que todavía no envía y mantiene sus preferencias independientes. Guardar el pase no prueba que las notificaciones del teléfono estén habilitadas.

Las casillas individuales permiten marcar cualquier cliente, sin confundir selección con autorización de envío. Se muestran cuántos seleccionados están listos y cuántos necesitan completar requisitos. **Revisar antes de enviar** está disponible con al menos un seleccionado: título/mensaje son obligatorios y la revisión muestra el texto y todos los contactos elegidos, incluso en DEMO o si les faltan requisitos. En esos casos es una vista previa sin crear ni despachar una campaña; explica los motivos y bloquea únicamente Enviar. No se envía silenciosamente solo a una parte de la selección. Para enviar, corrige los requisitos o desmarca esos contactos.

Seleccionar todos incluye los elegibles de **todas las páginas**, con exclusiones individuales; la selección y el borrador persisten al paginar en la misma pestaña. Cambiar criterios (incluido Google Wallet) limpia la selección. El servidor resuelve y valida los IDs contra el local y el filtro firmado (vigencia de una hora), rechazando selecciones obsoletas. DEMO no simula aceptación de mensajes. El campo y registros históricos del antiguo permiso Wallet se conservan sin migrar ni convertirlos en consentimientos ficticios, pero ya no afectan a los envíos ni se muestran como controles activos.

Sin el límite anterior de 50 ni lotes manuales de 10: al confirmar, se registran jobs por destinatario y el worker supervisado los procesa; la pantalla consulta su estado. Si se interrumpe, los jobs nuevos se recuperan de DB después del lease (hasta 15 minutos tras cierre forzado). Los aceptados no se repiten y los inciertos se comprueban por GET, nunca por otro POST. No hay hilos daemon de campañas. Los pendientes históricos sin job no se adoptan automáticamente.

Máximo 3 solicitudes de aviso/pase/24 h y cuotas adicionales Google. Los mensajes silenciosos no consumen nuestra cuota local de avisos. Se conserva un mensaje propio vigente, se retiran solo IDs acreditados de mensajes propios anteriores y se mantienen los ajenos (máximo API de diez). El historial local completo está paginado en Mensajes. «Aceptado por Google» no significa entregado/leído/push recibido; un resultado incierto se concilia por GET sin repetir POST.

### Avisos de la app (PWA)

Es un canal **separado de Google Wallet**: no usa `hasUsers` ni el permiso Wallet. El cliente lo activa opcionalmente desde **Mis datos** en producción; desarrollo y test no simulan push. Requiere HTTPS, una clave VAPID local y un service worker registrado.

```bash
python app.py --init-push   # genera instance/vapid-private.pem con permisos privados; no arranca servicios
```

Con `PWA_PUSH_ENABLED=1`, `PUBLIC_BASE_URL` HTTPS, `PWA_VAPID_SUBJECT` y la clave privada configurada en `PWA_VAPID_PRIVATE_KEY_FILE` (por defecto `instance/vapid-private.pem`), el negocio redacta, revisa y confirma un aviso; se encolan entregas persistentes por dispositivo y el worker aplica backoff sin crear entregas duplicadas. Agotado el backoff, **Reintentar pendientes** crea un nuevo trabajo para las entregas todavía no aceptadas. Los avisos vencidos se marcan como caducados antes de llamar al proveedor, sin reenviar ni borrar el historial, y el estado del destinatario se actualiza. Un endpoint no perteneciente a un servicio push público conocido se rechaza. La suscripción local no prueba recepción física. No existe una API nativa de Google Wallet para push arbitrario: los avisos del pase siguen siendo mensajes/actualizaciones de campos.

Un timeout o una respuesta perdida puede significar que el proveedor ya aceptó el
aviso. Esas entregas quedan con resultado incierto y **no se repiten automáticamente**;
el reintento manual advierte que puede mostrar otro aviso. Los endpoints 404/410 se
desactivan conservando el historial y sus referencias. Véanse las
[garantías del editor y correcciones asociadas](docs/editor-visual.md). Navegación por rol, empleados y diseño adaptativo: [docs/adaptive-ui.md](docs/adaptive-ui.md).

### Apple Wallet

No está implementada la emisión Apple y no hay botones ficticios. Necesita certificados/Pass Type ID, .pkpass firmado, servicio HTTPS de registros/actualizaciones y APNs. Apple permite backgroundColor/foregroundColor/labelColor y campos sujetos a su plantilla; no se ofrecen controles Apple que el producto no puede aplicar. La futura baja usaría voided y una actualización del pase, no retirada forzosa del teléfono. [Referencia de capacidades](docs/wallet-daily-design.md).

## Descarga y recuperación

PNG vertical limpio, logo centrado, nombre del local/tarjeta, titular, progreso esencial y QR grande inferior con margen blanco y módulos sin interpolar. Comparte fondo y contraste con la web. Es una **instantánea**: no cambia un archivo ya descargado; el QR permanente consulta la tarjeta vigente en el local. Logos HTTPS se obtienen con IP pública fijada y TLS verificado, límites de tamaño/píxeles y sin conexiones a red privada; si un recurso no está accesible se mantiene identificación textual.

Teléfono + código privado recuperan la sesión; no hay SMS/OTP ficticio. Mis datos permite nombre, teléfono (cambio protegido por código), correo opcional y la preferencia independiente para WhatsApp futuro. El correo no se usa para recuperación ni envíos. Wallet no requiere otra casilla de permiso en RE-LOYAL; Web Push PWA tiene una activación separada, visible solo cuando producción está configurada. Sin código no se concede acceso por conocer un número.

## Configuración y datos

| Variable | Uso |
|---|---|
| `APP_ENV` | development / test / production; desarrollo y producción usan Google REAL |
| `GOOGLE_WALLET_MODE` | Legado, solo fixtures test; no cambia el producto habitual |
| `GOOGLE_WALLET_ISSUER_ID` | Emisor numérico; cambiarlo tras emitir requiere migración |
| `GOOGLE_WALLET_SERVICE_ACCOUNT_FILE` | JSON privado existente, nunca servido al navegador |
| `GOOGLE_WALLET_CLASS_SUFFIX` | Prefijo de IDs persistentes |
| `GOOGLE_WALLET_LOGO_URL` | Logo inicial al seed; el editor guarda el de cada local |
| `GOOGLE_WALLET_ORIGINS` | Orígenes de enlaces firmados, separados por comas |
| `SECRET_KEY` | Privada y estable; desarrollo persiste session.key si falta; producción exige clave explícita |
| `PORT` | 5000 por defecto |
| `PLATFORM_DATABASE` | `instance/platform.sqlite3` por defecto |
| `PUBLIC_BASE_URL` | Origen de enlaces públicos, opcional; LAN usa su IP explícita |
| `PUBLIC_ASSET_BASE_URL` | Hosting HTTPS para logos subidos que Google deba descargar |
| `PWA_PUSH_ENABLED` | 0 por defecto; 1 habilita Web Push con HTTPS y configuración VAPID válida |
| `PWA_VAPID_SUBJECT` | Contacto del operador para Web Push, normalmente `mailto:...` |
| `PWA_VAPID_PRIVATE_KEY_FILE` | Clave privada VAPID; `instance/vapid-private.pem` por defecto |
| `LOYALTY_TEST_TOOLS` | 0 normalmente; preferir flag temporal --loyalty-tests |

Las variables históricas `GOOGLE_WALLET_STAMP_*_URL` se conservan por compatibilidad, no son controles del editor nuevo. `.env`, credenciales, claves VAPID, DB y uploads están excluidos de Git. La DB piloto anterior `demo-mobile.sqlite3` se conserva intacta y separada. **Esquema v6:** `python app.py --migrate` aplica migraciones explícitas con backup consistente antes de cada versión; el arranque oficial también las aplica bajo lock y las fábricas operativas no migran. v6 conserva identidad, progreso, movimientos y jobs históricos sin adoptarlos; los snapshots heredados no se presentan como condiciones históricas verificadas. Las pruebas de esta etapa no migraron la DB operativa. No se añade ningún proveedor de correo, SMS, RCS o WhatsApp; Web Push usa directamente los servicios de los navegadores suscritos.

## Validar

```bash
python -B -m pytest -q -p no:cacheprovider -m 'not integration'
python -m pip check
git diff --check
```

Los tests locales simulan Google con credenciales temporales. Los tests `integration` son opt-in y pueden crear recursos reales. Una prueba REAL aislada de esta etapa confirmó por GET color inicial/cambiado, textos, saldo, nuevo ciclo en el mismo objeto y baja final `expired`; no confirma aspecto ni notificaciones en un teléfono. [Validación y recursos de prueba](docs/verification-daily.md), [mapa de pantallas](docs/ui-map.md).

Antes de internet: WSGI/TLS, claves no demo, recuperación de cuentas/OTP, privacidad/retención, backups probados, observabilidad y pruebas de carga. Esto sigue siendo un entorno local validado, no un despliegue comercial certificado.
