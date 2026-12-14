# Mensajes de Google Wallet y renovación de programas

## Cómo funcionan los mensajes

Cada mensaje se añade al pase de cada cliente con la API oficial `AddMessage`:

```
POST https://walletobjects.googleapis.com/walletobjects/v1/loyaltyObject/{objectId}/addMessage
{"message": {"id": "...", "header": "...", "body": "...", "messageType": "TEXT_AND_NOTIFY"}}
```

- El mensaje aparece en los **detalles** (reverso) de la tarjeta, resaltado como no leído, y Google Wallet muestra la notificación. El texto del aviso en la pantalla de bloqueo lo decide Google.
- Se envía **por pase**, nunca por clase, para respetar la segmentación y los clientes excluidos.
- No se usan la descripción, los módulos ni ningún campo de la tarjeta para comunicar. Los detalles de la tarjeta quedan vacíos por defecto para que lo único que se vea sean los mensajes.

## Mensaje temporal frente a información permanente

| | Información **permanente** | Mensaje **temporal** |
|---|---|---|
| Qué es | Condiciones, reglas, textos propios, premio, sellos, QR, título | Aviso del negocio (oferta, recordatorio, novedad) |
| Dónde se edita | Editor de la tarjeta («Detalles») | Mensajes y ficha del cliente |
| Cómo llega a Wallet | Campos del pase (`textModulesData`, saldo…) mediante la sincronización | `AddMessage` (`messages`) |
| Duración | Hasta que cambies el programa | Hasta que lo sustituyas, caduque o lo retires |

Reglas del sistema de mensajes temporales:

- **Un solo mensaje temporal activo por tarjeta.** Cada envío (individual o colectivo) se añade primero y, cuando Google lo acepta, se retira **solo el mensaje propio anterior**. Nunca queda una tarjeta sin mensaje durante el cambio.
- **Identificación por ID propio**, no por antigüedad: los mensajes enviados desde RE-LOYAL llevan el ID `rl-…` (y el sistema anterior, `reloyal-…`). Cualquier otro mensaje del pase, aunque sea antiguo, no se toca.
- **Nada permanente se modifica.** Las peticiones de sustitución, retirada y caducidad envían únicamente `{"messages": [...]}`; no incluyen módulos de texto, saldo, título ni imágenes. La sincronización normal de la tarjeta tampoco incluye `messages`, así que no borra el mensaje activo.
- **Caducidad opcional** (fecha, hasta el final de ese día): el worker retira cada minuto los mensajes vencidos; uno que vence sin haberse enviado se descarta («Caducó sin enviarse»). Sin fecha, queda hasta que lo sustituyas o retires.
- **Retirada manual** del mensaje activo de una tarjeta (ficha del cliente), de un destinatario o de todo un envío (detalle del mensaje). Si Google no confirma la retirada, queda «Retirando…» y puede reintentarse.
- **Historial completo:** nada se borra de la plataforma. Cada destinatario conserva su estado y se indica si el mensaje está «Activo en la tarjeta» o «Retirado: sustituido / retirado a mano / caducado».
- Un envío cuyo resultado se confirma tarde nunca desbanca a otro más reciente: se retira él.

## Límites y errores (y qué hace la aplicación)

| Situación | Comportamiento |
|---|---|
| Máximo **3 avisos** (`TEXT_AND_NOTIFY`) por pase cada 24 h | Se cuenta antes de enviar. Si un pase ya no tiene cupo, el mensaje se añade como `TEXT` (sin aviso) y el resumen lo indica. Si Google responde `QuotaExceededException`, se repite como `TEXT` |
| El cliente no guardó la tarjeta (`hasUsers` falso) | Se omite en el resumen («sin pase en Wallet»). Si dejó de estar guardada justo antes del envío, queda **No enviado** con el motivo |
| Un pase con 10 mensajes (máximo de Google) | Se retira el mensaje **propio** más antiguo para dejar sitio. Nunca se borran mensajes ajenos; si no hay ninguno propio, falla con el motivo |
| Fallo de red / límite de la API antes de enviar | Reintento automático con espera creciente (hasta 6 intentos) |
| Respuesta perdida después de enviar | Queda **Por comprobar**: nunca se reenvía solo. «Comprobar» consulta a Google (GET). Si pasados 10 minutos no aparece, pasa a **No enviado** y se puede reintentar con un mensaje nuevo |
| Doble clic / reenvío del formulario | Un único envío (token de la revisión) |

Texto: título hasta 28 caracteres y mensaje hasta 160, sin HTML ni enlaces. El cliente debe tener **activadas las notificaciones de Google Wallet** en su teléfono: el servidor no puede comprobarlo, y «Entregado a Wallet» significa que Google aceptó el mensaje, no que el teléfono lo mostrara.

## Configuración necesaria

Ninguna nueva: se reutilizan `GOOGLE_WALLET_ISSUER_ID`, la cuenta de servicio y la clase ya aprobada. Solo hace falta:

1. Que el **worker esté en marcha** (`python app.py` ya arranca web + worker; en servidor, el servicio `reloyal-worker`).
2. Que la clase del programa esté **aprobada** en Google Wallet Console (estado `APPROVED`).
3. Para recibir avisos en un teléfono de prueba: abrir Google Wallet → Ajustes → Notificaciones y activar las del pase.

## Prueba en un teléfono (5 minutos)

1. Guarda tu tarjeta en Google Wallet (botón de la tarjeta web) y comprueba en **Clientes → tu ficha** que aparece «Pase guardado».
2. Desde la ficha, escribe un mensaje individual con «Avisar al teléfono» marcado y pulsa **Enviar mensaje**.
3. En segundos debe llegar la notificación de Wallet; al tocarla verás la tarjeta con «Ver mensaje» y el texto en los detalles.
4. El detalle del envío en **Mensajes → Historial** debe mostrar «Entregado a Wallet · con aviso».
5. Repite tres veces seguidas y comprueba que el cuarto llega «sin aviso» (cupo de 3 en 24 h).

## Nuevo programa (renovación)

Editor de tarjeta → **Nuevo programa**:

1. Premio, promoción, sellos y vigencia (opcional). Puedes redactar un mensaje de anuncio.
2. **Revisión:** qué cambia, cuántos clientes empiezan de cero, cuántos tienen un premio sin canjear (se conserva y se entrega desde Escanear) y cuántas tarjetas de Wallet se actualizan.
3. **Confirmación explícita** (casilla) y «Aplicar». Se ejecuta una sola vez.

Las tarjetas de Google se actualizan en el mismo objeto (mismo QR e ID); no hay que volver a descargarlas. Si una actualización falla se reintenta sola y el editor muestra cuántas están pendientes, con «reintentar ahora». Los programas anteriores quedan en el historial de la página.
