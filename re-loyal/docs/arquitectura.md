# Arquitectura de RE-LOYAL v1

Flask + Jinja, SQLite, JavaScript sin framework. Un proceso web y un worker que habla con Google Wallet.

```text
web/        rutas HTTP por rol: auth, admin (plataforma), business (comercio), customer (cliente), pwa
services/   casos de uso: platform_service (clientes, sellos, recompensas), messaging (mensajes),
            loyalty_programs (ciclos), wallet_* (Google Wallet), apple_wallet (creador de Apple), demo
domain/     validación del programa y de los datos del cliente
repositories/ SQLite: migraciones por versión y outbox de trabajos
templates/ static/   interfaz (una sola hoja de estilos con tokens, un solo JS)
```

## Apartados del comercio

| Apartado | Ruta | Responsabilidad |
|---|---|---|
| Inicio | `/business/` | Cifras: clientes, nuevos, sellos 7/30 días, activas, por entregar; gráfica de 14 días |
| Clientes | `/business/customers` | Buscar, registrar, ver y editar un cliente, eliminarlo |
| Escanear | `/business/scan` | Cámara/QR → tarjeta → **Dar un sello** o **Entregar recompensa** |
| Tarjeta | `/business/program` | Editor visual (Google y Apple), publicar, compartir QR |
| Mensajes | `/business/messages` | Segmento → selección → mensaje → Enviar (preparado) |
| Negocio | `/business/settings` | Enlace público, estado de Google Wallet, instalar la app |

La plataforma (`/admin/`) solo crea y administra comercios; en producción es accesible únicamente desde `127.0.0.1`.

## Modelo de datos (esquema v11)

Núcleo del producto:

| Tabla | Contenido |
|---|---|
| `businesses`, `users` | Comercios y sus administradores. `users.role` = `admin` (plataforma) o `business`; todo comercio tiene un único dueño de cuenta activo |
| `programs`, `program_versions`, `loyalty_terms` | Programa de cada comercio: borrador, publicado, revisiones y condiciones inmutables de cada ciclo |
| `cards` | Cliente + tarjeta: nombre, teléfono, correo (opcional), `birth_date`, sellos, ciclo, `id` (QR) |
| `movements` | Cada sello y cada entrega (`kind`), con día, ciclo y operación idempotente |
| `earned_rewards`, `card_archive`, `cycle_resets` | Recompensas ganadas y ciclos cerrados |
| `message_drafts`, `message_recipients` | **Mensajes**: título, texto, segmento, y por destinatario el estado del envío a Wallet. No tocan los campos de la tarjeta |
| `program_renewals` | Historial de renovaciones: fecha, clientes afectados, premios conservados |
| `wallet_jobs`, `wallet_revocations`, `worker_heartbeats` | Cola durable hacia Google Wallet |
| `events`, `consents`, `customer_audit`, `media`, `auth_attempts` | Hechos, aceptación de condiciones, auditoría, imágenes por comercio, límites de intentos |

Todas las tablas de datos del comercio llevan `business_id` y las relaciones usan claves compuestas `(business_id, id)`: una tarjeta, un movimiento o un destinatario no pueden apuntar a otro comercio. Cada consulta de las rutas `/business` filtra por el comercio de la sesión.

**Tablas heredadas (sin uso).** La migración v9 es aditiva. Se conservan, sin código que las use, `wallet_campaigns`, `wallet_recipients`, `push_*`, `loyalty_promotions`, `loyalty_transitions`, `notifications`, `notification_attempts` y `message_templates`. Se pueden eliminar en una versión posterior, tras comprobar en el servidor que no contienen nada que se quiera conservar.

## Cliente final, QR y recuperación

- El cliente no tiene cuenta. Se registra con **nombre, teléfono, correo (opcional) y fecha de nacimiento** en `/p/<slug>` o lo registra el comercio en el mostrador.
- El QR contiene solo `cards.id`: 32 caracteres hexadecimales aleatorios. No incluye nombre, teléfono ni fecha.
- **Recuperación:** `/p/<slug>/recover` pide teléfono + fecha de nacimiento. La respuesta de error es única (no revela si el teléfono existe) y los fallos se limitan a 10 por IP cada 15 minutos. El código privado de versiones anteriores sigue funcionando como alternativa. Si el cliente no puede recuperar, el comercio abre su ficha y verifica sus datos.
- Los metadatos de Google Wallet y Apple no incluyen teléfono, correo ni fecha de nacimiento.
- Para una verificación más fuerte (SMS/WhatsApp) basta con añadir un segundo factor en `store.recover`; el resto del flujo no cambia.

## Sellos y recompensas

`PlatformService.movement` es la única vía. Protecciones: un sello por cliente y día (también entre ciclos), nunca por encima de la meta, y la misma pulsación repetida (`operation_key`) se registra una vez. Al llegar a la meta queda una recompensa pendiente; **Entregar recompensa** la marca, archiva el ciclo y abre el siguiente automáticamente (sin confirmaciones). Si el comercio cambia la meta, las tarjetas en curso terminan su ciclo con las condiciones con las que se emitieron.

## Mensajes (Google Wallet nativo)

`services/messaging.py` define los segmentos (**Cumpleaños**, **Cerca de completar**, **Clientes nuevos**, **Todos**) y envía cada mensaje con `AddMessage` sobre el objeto de cada cliente (`loyaltyObject/{id}/addMessage`) y `messageType = TEXT_AND_NOTIFY`. Aparece en los detalles de la tarjeta y Google Wallet manda la notificación. No se escribe nada en la descripción ni en los campos de la tarjeta. Guía de uso y límites: [mensajes-y-renovacion.md](mensajes-y-renovacion.md).

Cada tarjeta tiene **un solo mensaje temporal activo**: el siguiente lo sustituye (solo a él, por ID propio), puede caducar y retirarse a mano, y el historial se conserva; la información permanente de la tarjeta no se toca nunca.

Flujo: segmento → lista editable → título y mensaje → **Enviar** → resumen (cuántos con aviso, cuántos sin aviso, cuántos omitidos) → **Confirmar y enviar**. El envío es una cola (`wallet_jobs`, un trabajo por tarjeta) que procesa el worker; el historial (`message_drafts`, `message_recipients`) muestra el estado de cada destinatario. También hay mensaje individual desde la ficha del cliente.

## Programa: ediciones, vigencia y renovación

- **Edición ordinaria** (editor): diseño y textos; si cambias premio, promoción o sellos solo afecta a tarjetas nuevas y las que están en curso terminan su ciclo.
- **Vigencia** opcional (`valid_until`): vacía = indefinido. Al pasar la fecha no se dan sellos ni hay altas nuevas (los premios ganados se siguen entregando) y Google marca el pase como caducado (`validTimeInterval.end`).
- **Nuevo programa** (`services/renewal.py`): premio, promoción, sellos y vigencia nuevos; reinicia colectivamente los sellos tras una revisión y una confirmación explícita. Conserva clientes, historial y premios sin canjear; archiva cada ciclo (`card_archive`), guarda el registro en `program_renewals` y actualiza las tarjetas de Google sobre el mismo objeto.

## Google Wallet y Apple Wallet

Google: `wallet_sync` proyecta programa y tarjeta a `LoyaltyClass`/`LoyaltyObject` mediante la cola `wallet_jobs`; el worker (`python app.py --worker`) la procesa con reintentos y sin duplicar. Apple: el creador (`apple_wallet.pass_json`, vista previa del editor) está completo; el `.pkpass` firmado no se emite hasta tener los certificados de Apple (`APPLE_*`). Nada del flujo principal depende de esa licencia.

Más detalles en [wallet-auditoria.md](wallet-auditoria.md) y [wallet-capabilities.md](wallet-capabilities.md).
