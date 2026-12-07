# Validación: gestión cotidiana, diseño y bajas — 7/12/2026

## Implementado

- Eliminación confirmada por negocio y administrador en contexto: borra asociaciones, movimientos, recompensas, permisos y datos del cliente; actualiza totales y libera teléfono. Recuperación/QR anterior no autorizan la tarjeta nueva. No se borraron clientes existentes durante el desarrollo.
- Cola durable de baja Google: expira/redacta el pase existente; reintentos no bloquean el teléfono. No se afirma retirada forzosa de un pase del dispositivo ni eliminación de un PNG ya guardado.
- Gestionar local desde administrador, rol y actor originales conservados, identidad/contexto visibles y vuelta al panel. Permisos/CSRF ligados al local, incluidas pestañas antiguas.
- Menú con hamburguesa sin marco/fondo, 44×44 táctil; lista de clientes en fichas móviles y acciones contextuales.
- Ciclo normal después de canjear, sin perder recompensa pendiente ni aceptar excedentes; mismo QR/objeto y límite diario entre ciclos. Cantidades de prueba siguen detrás de flag explícito.
- Editor simplificado y Guardar y publicar del formulario actual; logo URL/archivo/arrastre, fondo e información adicional compatible. Sin controles de imágenes de sellos ni supuesto color de texto Google. Se conservan recursos/datos antiguos, no se los sobrescribe silenciosamente.
- PNG 960×1280 limpio con logo centrado, datos esenciales y QR inferior sin interpolación; logos HTTPS descargados con DNS público fijado y TLS verificado, sin SSRF hacia red privada.
- QR por cámara nativa o ZXing local, foto y código; identificar no otorga sello automáticamente. Manejo de permisos, parada, cambio de pestaña y rechazo de códigos ajenos.
- Errores de alta específicos en el formulario: teléfono duplicado devuelve 409 con recuperación visible, sin perder el nombre/teléfono introducidos.

## Prueba REAL aislada por API

Se creó **una clase técnica nueva y un objeto técnico nuevo**, usando el mismo recorrido HTTP/servicios de publicación y alta, en DB temporal. No se publicó el borrador real de Gol Dorado ni se alteraron sus clientes.

- Clase: `3388000000023206440.reloyal-demo-program-94c6e258cf0d43a8ac9ef94a55adce53`.
- Objeto: `3388000000023206440.card-2413470999564559a098ddf84cd9e737`.
- GET Google confirmó color `#bada49`, luego `#26355c` en la **misma clase**, y texto propio actualizado.
- El mismo objeto recibió 7 sellos, canje y nuevo ciclo normal con saldo 0. Se verificó por GET balance y mismo ID.
- La eliminación local solicitó baja; GET final confirmó `state=expired`. Nombre, saldo, QR y módulos se redactaron. La clase permanece como recurso técnico; Google no tiene DELETE de LoyaltyClass/Object.
- `hasUsers=false`: no se confirmó guardado ni apariencia en un teléfono; tampoco recepción de notificaciones push. No se enviaron campañas reales.

Se encontró en la DB real un borrador `#BADA49` y una publicación aún `#183E37`. Esto explica el verde observado sin presumir que Google ignore el parámetro. La corrección evita publicar sin guardar o seguir mostrando otro borrador como si ya estuviera aplicado.

## Navegador y pruebas locales

- **162 tests pasan**, 1 integración histórica excluida. `pip check` y `git diff --check` limpios.
- **98 comprobaciones Chromium** en 320/360/390/430/768/1280/1440 px: negocio, consumidor, confirmación de borrado, admin y entorno del local administrado. Sin overflow horizontal, imágenes rotas ni excepciones JS.
- Recorrido de navegador en DB aislada: login negocio → guardar/publicar fondo → alta → completar con prueba → canjear → ciclo 2 → descargar PNG → decodificar el QR con ZXing (sin BarcodeDetector) → identificar → dar un sello → repetir petición sin duplicar → login admin → gestionar local → eliminar con confirmación → registrar otra vez el mismo teléfono.
- Menú cerrado por defecto, sin columna reservada, foco interior/Escape/retorno verificados en los siete anchos.
- Tests cubren borrado de todas las asociaciones y fallos de revocación, aislamiento y contexto admin, ciclos, campos/colores y mismo objeto, protección SSRF, migraciones y capacidades existentes. La prueba histórica `integration` de escritura sigue excluida del conjunto local.

## Límites que no se ocultan

- Cámara óptica y permisos reales iPhone/Android: pendientes en dispositivo. HTTPS/localhost es requisito del navegador; HTTP LAN usa foto/código, no se desactiva seguridad del navegador.
- Apple Wallet: documentación investigada, pero no hay emisión Apple/certificados/actualización APNs configurada. No se ofrece un pase o botón Apple ficticio.
- Google controla aprobación, disposición, caché y actualización del teléfono. API y objeto existentes fueron comprobados; aspecto físico/push no se infieren de un HTTP 200.
- Un PNG ya descargado es estático y no puede eliminarse remotamente; el saldo impreso no autoriza un canje.

## Conservación

Se migró la DB real v2→v3, con `instance/platform.pre-v3.sqlite3`. Se compararon todas las columnas/filas anteriores: valores idénticos, con IDs, cuentas, progreso y borradores/publicaciones conservados. `foreign_key_check` sin errores. SHA-256 de `.env`, JSON de credenciales y base piloto antigua: intactos; backups/datos siguen excluidos de Git. La configuración persistente continúa DEMO; REAL fue un override del proceso para la prueba controlada. Sin commit/push.
