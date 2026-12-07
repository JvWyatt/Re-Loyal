# Validación de la reconstrucción

## Resultado local
- 115 tests pasan; 1 integración histórica de escritura excluida deliberadamente.
- `pip check` y `git diff --check` limpios.
- Chromium: 70 combinaciones (10 páginas × 320, 360, 390, 430, 768, 1280, 1440 px), incluyendo tarjeta/perfil del consumidor y QR del negocio, sin overflow horizontal, imágenes rotas ni excepciones JS. El recorrido UI final usó una DB temporal aislada. Vista previa dinámica comprobada en navegador.
- Administrador/negocio: autenticación, roles, crear/editar/desactivar, cambio de contraseña revoca sesiones.
- Consumidor: inscripción, sesión propia por negocio, recuperación con secreto, edición controlada, PNG, progreso y consentimiento/baja.
- FKs multiempresa, duplicados, concurrencia de altas/sellos, límite diario, canje único y rollback si falla la escritura del outbox comprobados.
- Pruebas del contrato REST: POST de clase/objeto, PATCH del mismo objeto, revisión pendiente, conflictos de identidad/QR, hasUsers, fallo externo y reintento con IDs iguales, publicación sin pérdida de sellos, banner público sin datos personales.

## Recorrido REAL comprobado

1. Sesión de Gol Dorado iniciada por HTTP autenticado.
2. Publicación normal: clase propia nueva, revisión 1 aprobada por Google.
3. Alta normal en `/p/gol-dorado`: tarjeta `c5ce2532056a49af8c44aafc87e06d79` y objeto persistente `3388000000023206440.card-c5ce2532056a49af8c44aafc87e06d79`.
4. Primer insert rechazado por enum notifyPreference; se corrigió a `NOTIFY_ON_UPDATE` solo en PATCH. El reintento recuperó la misma tarjeta/ID, no otro registro.
5. Enlace Save to Wallet generado automáticamente en la página del cliente, sin IDs manuales.
6. POST autenticado de sello: HTTP 303; DB 1/7, historial único, web 1/7, wallet_version=version=2.
7. GET independiente Google confirmó balance.int=1 en ese mismo objeto. Una sincronización posterior con la implementación final volvió a confirmar 1/7.

Clase nueva: `3388000000023206440.reloyal-demo-program-6d33243fdc0246649b08bcf0fd2bc06d`.
Se creó **una clase nueva y un objeto nuevo**; no se borraron recursos previos. Solo se usó REAL como variable del proceso; la configuración persistente sigue DEMO.

## Lo que NO se afirma
- Google devuelve hasUsers=false: **no se confirmó guardar el pase en una cuenta Google** ni verlo en un dispositivo. Ese paso requiere usuario autorizado.
- No se confirmó recepción de notificaciones push; Google controla notificaciones/propagación.
- Banner de sellos implementado y probado localmente y por contrato, no servido a Google en esta prueba: falta URL HTTPS pública para ese recurso dinámico. Se usó el logo HTTPS existente para la emisión real.
- No se probó cámara física ni una etiqueta NFC física. URL URI NDEF y alternativa manual disponibles; BarcodeDetector depende del navegador/HTTPS.
- WhatsApp: no proveedor ni envíos; solo eventos, consentimiento, plantillas y outbox bloqueado.
- No se desplegó ni se declara listo para internet. Solo desarrollo local, cuentas ficticias y datos de prueba.

## Conservación
Comparación SHA-256 antes/después: `.env`, JSON privado de la cuenta de servicio y `instance/demo-mobile.sqlite3` **intactos**. Datos nuevos únicamente en `instance/platform.sqlite3`; secretos/DB/uploads excluidos de Git. Servidores de prueba detenidos. Sin commit ni push.
