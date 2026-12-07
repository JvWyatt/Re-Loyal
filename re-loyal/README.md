# RE-LOYAL

> **Referencia principal del proyecto:** [README de la raíz](../README.md). Para instalación, configuración y ejecución prevalece ese documento. Esta guía conserva recorridos y detalles de la aplicación; las decisiones de consolidación pendientes están en [la auditoría integral](docs/auditoria-consolidacion.md). Los informes de etapas anteriores no son procedimientos alternativos de arranque.

Plataforma de fidelización para locales: Flask/Jinja, SQLite y JavaScript sin framework. Administrador, negocio y cliente comparten una aplicación con permisos e identidad separados. Logo oficial `RL.png` servido sin modificaciones junto al nombre **RE-LOYAL**.

## Iniciar en la computadora

Desde `re-loyal/`:

```bash
source .venv/bin/activate           # Windows: .venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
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
2. **Tu tarjeta:** nombre, logo por archivo/URL/arrastre, color de fondo, recompensa y meta. **Guardar y publicar** aplica los datos actuales del formulario, no un borrador anterior. **Guardar borrador** no modifica pases. El texto web/PNG se contrasta automáticamente; Google controla el texto de Wallet.
3. **Información visible:** casillas para recompensa, estado, restantes, descripción y condiciones; hasta tres textos propios de detalles, en el orden de las filas. No se puede modificar el saldo, titular ni QR desde esos textos. Google decide el encuadre/posición final.
4. **Compartir programa:** URL única, QR descargable y la misma URL para registro URI NDEF de NFC. No es Smart Tap.
5. **Cliente → `/p/gol-dorado`:** nombre, teléfono y condiciones. Sin casilla adicional de permiso Wallet: tener el pase guardado habilita los mensajes del negocio en ese canal. Tarjeta/QR propios y código privado de recuperación. El duplicado muestra el motivo en el formulario y permite recuperar, sin crear otro registro.
6. **Dar sellos:** buscar por código, cámara o foto del QR. Escanear identifica la tarjeta; **no otorga sellos sin confirmación del negocio**. Pertenencia al local, permisos, límite diario e idempotencia se validan en servidor.
7. **Meta completa:** recompensa disponible; no se aceptan sellos que excedan la meta ni mientras esté pendiente de canje. Confirmar entrega la registra una vez. **Comenzar nuevo ciclo** pone el saldo en cero después del canje, conservando historial, titular, QR e ID de objeto Wallet. El máximo diario se aplica también entre ciclos.
8. **Clientes:** comparaciones de sellos faltantes (Igual a, Mayor que, Menor que, Entre), recompensas pendientes y mensajes Google. La meta publicada aparece junto al filtro. La lista se convierte en fichas en móvil. Eliminar abre una confirmación explícita.

### Eliminar un cliente

Negocio y administrador en contexto del local pueden eliminarlo. Se borran tarjeta, movimientos, recompensas, consentimientos, eventos y asociaciones de notificaciones/campañas; las campañas compartidas permanecen para sus otros destinatarios. Se actualizan totales y se libera el teléfono inmediatamente. Registrarlo de nuevo crea **otro ID**, no recupera el pase eliminado ni acepta el código de recuperación anterior.

Si tenía objeto Google, una cola mínima sin nombre/teléfono conserva los IDs necesarios para expirar/redactar el pase. Se solicita la baja inmediatamente en REAL; ante fallos o trabajos en curso queda pendiente. **Ajustes → Actualizar pendientes** o `--sync-wallet` reintentan. Google no ofrece DELETE de LoyaltyObject ni retirada forzosa del teléfono: el pase se marca `EXPIRED`, el QR viejo deja de identificar un cliente válido y la persona puede borrarlo de su Wallet. Un PNG guardado fuera de RE-LOYAL no puede borrarse remotamente; el servidor siempre valida el QR antes de un movimiento.

Las copias de seguridad son snapshots de recuperación y pueden contener datos anteriores; no se afirma borrado forense de backups o páginas SQLite.

## Pruebas rápidas de fidelización

```bash
python app.py --loyalty-tests
# Misma prueba con sincronización Google real:
GOOGLE_WALLET_MODE=real python app.py --loyalty-tests
```

En **Dar sellos → Probar el ciclo** añade una cantidad personalizada y confirma. Queda auditada como prueba, nunca excede los sellos pendientes. El uso normal sigue siendo un sello por cliente/día (zona horaria del servidor). Nuevos ciclos normales no necesitan este flag.

## Teléfono en la misma Wi-Fi

```bash
python app.py --lan-test
# También permitir login y gestión del negocio desde el teléfono:
python app.py --lan-test --lan-business
# Ejemplo de interfaz/puerto explícitos:
python app.py --lan-test --lan-business --lan-ip 192.168.1.20 --port 5050
```

Abre `http://IP:PUERTO/p/gol-dorado` como cliente y `http://IP:PUERTO/login` como negocio. Usa el QR de Compartir: no contiene localhost. Sin `--lan-business`, las áreas del negocio siguen limitadas a la computadora; el administrador general permanece en loopback durante estas pruebas. LAN es opt-in, privada y solo DEMO, sin llamadas Google. HTTP Wi-Fi no cifra contraseñas/datos: **solo cuentas y datos ficticios**, sin abrir firewall, túneles ni publicar el servidor.

### Cámara y foto

La cámara en vivo necesita **HTTPS o localhost**, permiso y cámara disponible. Usa BarcodeDetector si admite QR y ZXing local como alternativa (también navegadores sin BarcodeDetector). Se detiene al salir/ocultar la página, a los 45 s o al pulsar Detener. En HTTP LAN se puede usar el selector **Leer una foto del QR** (incluida captura del dispositivo cuando el navegador la ofrece) o pegar el código manual.

La foto se decodifica en el navegador, no se sube. El bundle ZXing 0.1.5 y su licencia están en `static/vendor/zxing/`; no depende de un CDN. La lectura de una descarga PNG y el paso hasta otorgar un sello se comprobaron en Chromium; cámara óptica/permisos en un teléfono físico siguen requiriendo una prueba en dispositivo.

## Google Wallet

```bash
python app.py --check-wallet       # OAuth + GET, solo lectura
GOOGLE_WALLET_MODE=real python app.py
GOOGLE_WALLET_MODE=real python app.py --sync-wallet
```

PowerShell: `$env:GOOGLE_WALLET_MODE='real'; python app.py`. REAL puede crear/actualizar pases al publicar/inscribir/otorgar; no lo uses como prueba inocua de interfaz. DEMO local no llama a Google y no es el Demo Mode del emisor, donde solo cuentas Google autorizadas pueden guardar pases.

### Color y actualización de pases existentes

Se comprobó que Gol Dorado tenía un color distinto en borrador y publicado: `#BADA49` frente a `#183E37`. No era prueba de que Google ignorara la configuración. El nuevo botón guarda y publica el formulario en una operación. El API recibe y verifica **LoyaltyClass.hexBackgroundColor** y el logo; después actualiza los objetos existentes, sin cambiar IDs/QR/sellos. No se publicó automáticamente el borrador del local durante el desarrollo.

Se retiraron de la interfaz las imágenes de sellos y el contraste secundario que no controlaba texto nativo Google. Nuevos PATCH limpian heroImage/imagen de recompensa antiguos para que no cubran el fondo. Los archivos y versiones históricas no se eliminan. Native Google admite más imágenes, pero esta tarjeta usa deliberadamente logo, fondo, información y QR, sin un editor de recursos que no se aprovechan.

La clase propaga diseño general; los módulos individuales mantienen saldo/recompensa. Publicar sincroniza los pases existentes. Si hay un error externo, DB/web quedan correctas y el trabajo permanece pendiente, con reintento desde Ajustes o CLI. Google puede requerir aprobación de la clase y controla caché, disposición y propagación a dispositivos. **No hace falta volver a agregar el pase por cambiar color, logo o textos**, siempre que el mismo objeto siga válido.

La meta queda bloqueada con tarjetas emitidas para no cambiar recompensas prometidas. Cambiar reglas no es lo mismo que cambiar diseño. Si se eliminan todas las tarjetas se puede cambiar la meta para las altas siguientes.

### Estados y mensajes

`disabled`: DEMO; `pending`: requiere sincronización; `ready`: objeto preparado. **Guardado** solo si Google informa `hasUsers=true`; un enlace o un clic no lo confirma.

En **Clientes**, filtra por sellos faltantes → selecciona → redacta → revisa y confirma. **El único criterio de disponibilidad del destinatario es tener el pase guardado (`hasUsers`).** Ni `wallet_consent` ni `wallet_state` bloquean los mensajes. Los cuatro comparadores usan enteros entre cero y la meta publicada; Entre incluye extremos. Los filtros numéricos excluyen tarjetas ya canjeadas: cero identifica una recompensa pendiente, no una ya entregada. Limpiar muestra todas las tarjetas con su estado explícito.

Puedes combinarlo con **Google Wallet → Todos / Pase guardado / Guardado no confirmado**. Se usa la última confirmación `hasUsers` de Google, nunca el mero clic en Agregar; antes de enviar se vuelve a comprobar el objeto en Google. Quienes no tienen pase guardado no reciben mensajes Wallet y pueden separarse para una futura implementación WhatsApp, que todavía no envía y mantiene sus preferencias independientes. Guardar el pase no prueba que las notificaciones del teléfono estén habilitadas.

Las casillas individuales permiten marcar cualquier cliente, sin confundir selección con autorización de envío. Se muestran cuántos seleccionados están listos y cuántos necesitan completar requisitos. **Revisar antes de enviar** está disponible con al menos un seleccionado: título/mensaje son obligatorios y la revisión muestra el texto y todos los contactos elegidos, incluso en DEMO o si les faltan requisitos. En esos casos es una vista previa sin crear ni despachar una campaña; explica los motivos y bloquea únicamente Enviar. No se envía silenciosamente solo a una parte de la selección. Para enviar, corrige los requisitos o desmarca esos contactos.

Seleccionar todos incluye los elegibles de **todas las páginas**, con exclusiones individuales; la selección y el borrador persisten al paginar en la misma pestaña. Cambiar criterios (incluido Google Wallet) limpia la selección. El servidor resuelve y valida los IDs contra el local y el filtro firmado (vigencia de una hora), rechazando selecciones obsoletas. DEMO no simula aceptación de mensajes. El campo y registros históricos del antiguo permiso Wallet se conservan sin migrar ni convertirlos en consentimientos ficticios, pero ya no afectan a los envíos ni se muestran como controles activos.

Sin el límite anterior de 50 ni lotes manuales de 10: al confirmar, el servidor procesa toda la cola en segundo plano y la pantalla consulta su estado. Si el proceso se interrumpe, los destinatarios quedan en DB: reanudar pendientes no repite aceptados ni inciertos. Un trabajo marcado «Procesando» por una interrupción se comprueba sin reenviar, después de su lease de cinco minutos. El hilo local no sustituye un worker de producción supervisado.

Máximo 3 avisos/pase/24 h, hasta 10 mensajes en un objeto y cuotas adicionales de Google. No se borran mensajes anteriores silenciosamente. Se muestran resultados aceptados, parciales, fallidos o inciertos. «Aceptado por Google» no significa entregado/leído/push recibido. Un resultado incierto se concilia por GET sin repetir el POST a ciegas. WhatsApp no es necesario para este canal. [Verificación de segmentación y envío](docs/verification-segmentation.md).

### Apple Wallet

No está implementada la emisión Apple y no hay botones ficticios. Necesita certificados/Pass Type ID, .pkpass firmado, servicio HTTPS de registros/actualizaciones y APNs. Apple permite backgroundColor/foregroundColor/labelColor y campos sujetos a su plantilla; no se ofrecen controles Apple que el producto no puede aplicar. La futura baja usaría voided y una actualización del pase, no retirada forzosa del teléfono. [Referencia de capacidades](docs/wallet-daily-design.md).

## Descarga y recuperación

PNG vertical limpio, logo centrado, nombre del local/tarjeta, titular, progreso esencial y QR grande inferior con margen blanco y módulos sin interpolar. Comparte fondo y contraste con la web. Es una **instantánea**: no cambia un archivo ya descargado; el QR permanente consulta la tarjeta vigente en el local. Logos HTTPS se obtienen con IP pública fijada y TLS verificado, límites de tamaño/píxeles y sin conexiones a red privada; si un recurso no está accesible se mantiene identificación textual.

Teléfono + código privado recuperan la sesión; no hay SMS/OTP ficticio. Mis datos permite nombre y teléfono (cambio de teléfono exige código), además de la preferencia independiente para WhatsApp futuro. Wallet no requiere otra casilla de permiso en RE-LOYAL. Sin código no se concede acceso por conocer un número.

## Configuración y datos

| Variable | Uso |
|---|---|
| `GOOGLE_WALLET_MODE` | demo / real explícito |
| `GOOGLE_WALLET_ISSUER_ID` | Emisor numérico; cambiarlo tras emitir requiere migración |
| `GOOGLE_WALLET_SERVICE_ACCOUNT_FILE` | JSON privado existente, nunca servido al navegador |
| `GOOGLE_WALLET_CLASS_SUFFIX` | Prefijo de IDs persistentes |
| `GOOGLE_WALLET_LOGO_URL` | Logo inicial al seed; el editor guarda el de cada local |
| `GOOGLE_WALLET_ORIGINS` | Orígenes de enlaces firmados, separados por comas |
| `SECRET_KEY` | Clave privada estable de sesiones; si falta es efímera |
| `PORT` | 5000 por defecto |
| `PLATFORM_DATABASE` | `instance/platform.sqlite3` por defecto |
| `PUBLIC_BASE_URL` | Origen de enlaces públicos, opcional; LAN usa su IP explícita |
| `PUBLIC_ASSET_BASE_URL` | Hosting HTTPS para logos subidos que Google deba descargar |
| `LOYALTY_TEST_TOOLS` | 0 normalmente; preferir flag temporal --loyalty-tests |

Las variables históricas `GOOGLE_WALLET_STAMP_*_URL` se conservan por compatibilidad, no son controles del editor nuevo. `.env`, credenciales, DB y uploads excluidos de Git. La DB piloto anterior `demo-mobile.sqlite3` se conserva intacta y separada. Esquema v3 con backup `platform.pre-v3.sqlite3` antes de migrar una v2; conserva datos e IDs. WhatsApp solo dispone de eventos/plantillas/outbox bloqueado sin proveedor; [arquitectura futura](docs/notifications.md).

## Validar

```bash
python -B -m pytest -q -p no:cacheprovider -m 'not integration'
python -m pip check
git diff --check
```

Los tests locales simulan Google con credenciales temporales. Los tests `integration` son opt-in y pueden crear recursos reales. Una prueba REAL aislada de esta etapa confirmó por GET color inicial/cambiado, textos, saldo, nuevo ciclo en el mismo objeto y baja final `expired`; no confirma aspecto ni notificaciones en un teléfono. [Validación y recursos de prueba](docs/verification-daily.md), [mapa de pantallas](docs/ui-map.md).

Antes de internet: WSGI/TLS, claves no demo, recuperación de cuentas/OTP, privacidad/retención, backups probados, observabilidad y pruebas de carga. Esto sigue siendo un entorno local validado, no un despliegue comercial certificado.
