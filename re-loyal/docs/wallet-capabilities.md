# Wallet: capacidades verificadas y decisiones de interfaz

**Actualización de producto:** el editor de gestión cotidiana ahora elimina los controles de imágenes de sellos y contraste secundario. Conserva logo, fondo e información compatible. Las capacidades teóricas y decisiones históricas descritas abajo no equivalen a opciones del editor actual; véase [diseño actual y bajas](wallet-daily-design.md).

Consulta de documentación oficial: **7 de diciembre de 2026**. Se distingue soporte de la API, implementación en RE-LOYAL y validación en un dispositivo.

## 1. Mensajes y notificaciones

| Capacidad | Google Wallet Loyalty | Apple Wallet storeCard |
|---|---|---|
| Cambio de saldo | PATCH de loyaltyPoints.balance; notifyPreference=NOTIFY_ON_UPDATE solicita aviso para ese campo admitido | Actualizar el pase firmado con el mismo serial; notificar por APNs para que el dispositivo descargue la nueva versión |
| Mensaje personalizado | addMessage sobre el **objeto individual**, messageType=TEXT_AND_NOTIFY. Texto en detalles y solicitud de notificación | No hay un addMessage equivalente. Se actualiza un campo real del pase; changeMessage con %@ puede describir el nuevo valor |
| Texto de la pantalla bloqueada | Google controla su representación; el aviso puede llevar a «Ver mensaje» | El push de actualización tiene payload vacío, no texto de marketing libre. El sistema compara cambios del pase y puede mostrar changeMessage |
| Límites | Máximo 3 mensajes que solicitan push en 24 h; máximo 10 mensajes en el objeto. Puede haber throttling adicional y cuotas compartidas con otras fuentes | No se extrapola la cuota Google. Apple puede agrupar/perder pushes; recomienda avisos importantes y no innecesarios. Relevancia por ubicación no es mensajería libre |
| Requisitos | Pase guardado; notificaciones habilitadas por el usuario; permisos issuer/OAuth; políticas de contenido y antispam | Apple Developer, Pass Type ID/certificado y clave, firma de .pkpass, servicio HTTPS, registro de dispositivos/tokens y APNs |
| En RE-LOYAL | **Implementado**: segmentar → redactar → revisar/confirmar → estados por destinatario | **No integrado**. No hay opción de envío Apple ficticia |

Los mensajes sobre sellos, meta o recompensa son técnicamente viables en Google. Ya existe la solicitud de aviso por cambios de balance; esta etapa añade mensajes personalizados **manuales**, no campañas automáticas disparadas por cada sello. No se duplica automáticamente un aviso de saldo con otro mensaje de recompensa. Los ejemplos de promociones deben relacionarse con el programa y respetar políticas, consentimiento y cuotas.

En Apple, una futura integración podría actualizar saldo/recompensa y sus changeMessage, pero no se debe tratar un push vacío como una API de chat ni manipular campos para forzar alertas publicitarias. Requiere validar las condiciones vigentes de Apple y el comportamiento en dispositivo antes de ofrecer campañas. Sin certificados, emisión y servicio de actualización no existe un destinatario Apple real al que enviar.

### Controles implementados
- Filtro único de sellos faltantes: Igual a, Mayor que, Menor que y Entre inclusivo. Meta publicada visible y límites dinámicos. Sin filtro se ven todas las tarjetas; con filtro numérico se excluyen las ya canjeadas.
- Selección individual o conjunta de elegibles, incluidas todas las páginas y exclusiones individuales. Sin el antiguo límite de 50 ni lotes manuales de 10; procesamiento completo en segundo plano, con estado consultable y reanudación segura tras interrupciones. [Validación actual](verification-segmentation.md).
- Google Wallet usa únicamente **pase guardado (`hasUsers`)** como criterio del destinatario, sin casilla de permiso adicional ni requisito de sincronización. `wallet_consent` queda histórico y no bloquea mensajes ni cancela pendientes al editar el perfil. WhatsApp futuro mantiene su preferencia independiente; no se deduce su permiso de haber guardado Wallet.
- GET previo vuelve a comprobar identidad y hasUsers antes de addMessage. Nunca usar LoyaltyClass.addMessage para una segmentación individual.
- Revisión guardada en servidor; el POST final no puede sustituir título/destinatarios sin otra revisión. Todos los POST tienen CSRF y rol/tenant.
- Contador local conservador de 3 solicitudes aceptadas/inciertas en 24 h, lease por destinatario y mensaje con ID persistente. Google impone sus propios límites además del contador local.
- «Aceptado por Google» **no significa entregado, leído ni push recibido**. No hay tracking de lectura inventado.
- Un timeout puede haber ocurrido después del envío: queda «Resultado incierto». «Comprobar sin reenviar» hace solo GET. La existencia del ID confirma aceptación; si no aparece, no se reenvía automáticamente. Google permite IDs repetidos, por lo que no se presume idempotencia de addMessage.
- Un resultado incierto reserva cuota y bloquea otros avisos a ese pase durante 24 h, no para siempre. Después se puede revisar una campaña nueva; la campaña incierta original nunca se repite automáticamente. La conciliación de un resultado pasado es de solo lectura y sigue siendo posible tras una baja, sin volver a notificar.
- Un pase lleno (10 mensajes) se rechaza con explicación, sin borrar mensajes anteriores silenciosamente. El ciclo de retención/borrado de mensajes será una decisión futura explícita.
- DEMO no envía ni simula aceptación. No se realizaron campañas reales durante la implementación; los contratos y recorridos HTTP usan transporte Google simulado. La recepción push en un dispositivo sigue pendiente de validación con una cuenta autorizada.

## 2. Sellos gráficos e imágenes

**El logo no tiene por qué ser la única imagen. Ninguna Wallet ofrece una cuadrícula nativa de sellos individuales editable desde la API.**

Google admite programLogo, heroImage (banner) e imageModulesData.mainImage. Es posible componer una imagen de 0/7, 1/7… y cambiar la URI del heroImage al actualizar **el mismo objeto**. Es una imagen del progreso, no elementos táctiles independientes. Mantener loyaltyPoints y texto permite leer el saldo aunque la imagen no cargue y mejora accesibilidad/localización.

RE-LOYAL ya compone sellos locales/subidos y sirve URLs versionadas por programa/revisión/progreso, sin nombre ni teléfono. Se conserva ese flujo sin modificar los recursos de pases existentes. Para que Google pueda descargarlos se necesita PUBLIC_ASSET_BASE_URL HTTPS público; una IP LAN/localhost no sirve. Las imágenes remotas de sellos se ven en la web, pero el servidor no las descarga para componer PNG (evita SSRF); se usan formas de respaldo. El logo HTTPS y la imagen HTTPS de recompensa pueden ir directamente a Google.

La guía Google consultada recomienda logo PNG cuadrado mínimo 660×660 y zona de seguridad del 15%; para heroImage, actualmente 1032×812, aproximadamente 5:4, sin texto incrustado. El banner histórico del proyecto es 1032×336: es un recurso existente, no una promesa de cumplir la recomendación visual más reciente. Cambiar su encuadre/renderizado se pospone hasta validar el pase en dispositivo; no se reescriben imágenes existentes ni se fuerza una nueva apariencia sin esa prueba. La guía también permite imágenes adicionales (mínimo recomendado 1860 px de ancho); el API no permite posicionar arbitrariamente cada sello.

Apple storeCard admite icon, logo y **strip.png**, con variantes @2x/@3x; puede empaquetarse una tira de sellos por progreso y actualizar el pase manteniendo su serial. Las áreas se escalan/recortan según el estilo/dispositivo; la guía de formato advierte que strip no se muestra en Apple Watch. Otros estilos admiten recursos distintos (por ejemplo thumbnail en generic); no se ofrecen todos como si fueran intercambiables. Apple incluye las imágenes en el paquete firmado; no basta cambiar una URL externa.

## 3. Opciones de diseño con efecto real

| Opción del editor | Web / PNG | Google actual | Apple futuro |
|---|---|---|---|
| Logo | Sí, también cabecera del local/admin | programLogo, máscara circular controlada por Google | logo/icon apropiados al formato; no implementado |
| Color de fondo | Sí | hexBackgroundColor | backgroundColor; no implementado |
| Contraste secundario | Texto web/PNG y píxeles del banner compuesto | **No controla el texto nativo**; Google elige contraste | foregroundColor/labelColor podrían configurarse al integrar; no ofrecer ahora |
| Sellos vacío/completo/final | Sí | Solo imagen compuesta con hosting público | Composición de strip al integrar; no ofrecer ahora |
| Imagen de recompensa | Sí | imageModulesData si la URI es pública | Depende del estilo; no asumir un campo equivalente |
| Fuente, posiciones, botones | Web definida por RE-LOYAL | Plantilla y tipografía de Google | Plantilla de Apple |

Se conservan los valores actuales. El editor muestra lo esencial y coloca contraste/arte de progreso en opciones avanzadas, con su alcance explícito. No se añaden controles de fuentes, disposición arbitraria ni colores Apple que no se apliquen realmente.

## Fuentes

Google:
- https://developers.google.com/wallet/retail/loyalty-cards/use-cases/trigger-push-notifications
- https://developers.google.com/wallet/reference/rest/v1/loyaltyobject/addmessage
- https://developers.google.com/wallet/reference/rest/v1/Message
- https://developers.google.com/wallet/retail/loyalty-cards/resources/brand-guidelines

Apple:
- https://developer.apple.com/wallet/get-started/
- https://developer.apple.com/documentation/walletpasses/passfieldcontent (changeMessage)
- https://developer.apple.com/library/archive/documentation/UserExperience/Conceptual/PassKit_PG/Updating.html
- https://developer.apple.com/library/archive/documentation/UserExperience/Conceptual/PassKit_PG/Creating.html

UX aplicada:
- https://www.w3.org/WAI/ARIA/apg/patterns/dialog-modal/ — foco dentro del menú, Escape y retorno al activador, mediante dialog nativo.
- https://www.nngroup.com/articles/progressive-disclosure/ — acciones habituales visibles y detalles avanzados a petición; no esconder el contexto del local.
