# Notificaciones: contrato preparado

Este documento describe **WhatsApp futuro**, no el nuevo canal Google Wallet. Los mensajes Google se implementan independientemente en `wallet_campaigns.py`, con consentimiento separado; consulta [capacidades y límites](wallet-capabilities.md).

No hay proveedor configurado, credenciales de Meta ni envíos reales. La UI no promete recepción.

## Datos
- `events`: bienvenida, sello, recompensa y canje, asociados por FK a negocio/tarjeta.
- `message_templates`: plantillas locales versionadas por negocio/canal, cuerpo parametrizado y campos de aprobación/ID externo. No se marcan aprobadas automáticamente.
- `notifications`: outbox por evento único, canal, plantilla, estado, intentos, próximo intento y último error.
- `notification_attempts`: historial preparado para resultados/IDs reales de proveedor.
- `consents`: aceptación/revocación con fecha, canal/términos, revisión del programa o versión de preferencias.
- `businesses.communications` y `cards.marketing`: preferencias efectivas. Deshabilitar bloquea pendientes; volver a aceptar no reactiva mensajes históricos.

## Activación futura
Implementar `NotificationProvider.send` en un adaptador independiente (WhatsApp Cloud API o Business Platform). Credenciales exclusivamente servidor/gestor de secretos; nunca en programa o plantilla pública. Un worker debe: reclamar lease; comprobar negocio activo, opt-in vigente, baja y plantilla aprobada; construir parámetros desde datos actuales; usar idempotency key; registrar intentos/resultados; reintentar timeouts/429/5xx con backoff y límite; enviar errores definitivos a revisión. No duplicar un envío cuyo resultado sea incierto sin reconciliación con el proveedor.

WhatsApp necesita alta del negocio/número, autorizaciones, plantillas por idioma/categoría y política de ventana de atención de 24 horas. Mensajes iniciados por el negocio fuera de ventana necesitan plantillas aprobadas. El checkbox local no sustituye revisión legal ni las condiciones de Meta. Webhooks firmados deben registrar sent/delivered/read/failed y bajas; eliminar datos/teléfonos cuando corresponda. Historial no debe almacenar tokens ni contenidos privados innecesarios.

El canal es extensible: el mismo evento puede alimentar email/SMS posteriormente, con preferencias específicas. Las plantillas reminder/near_reward/promotion están preparadas, pero no hay scheduler de campañas ni segmentación que dispare comunicaciones. No confundir cola bloqueada con mensajes enviados.
