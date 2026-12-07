# Google Wallet — guía de integración para fidelización

Referencia de trabajo, 7 de diciembre de 2026. Síntesis y decisiones propuestas; no sustituye la especificación REST ni constituye una auditoría del repositorio.

## 1. Arquitectura y emisión

Usar LoyaltyClass para configuración compartida por programa y LoyaltyObject para cada tarjeta individual. Mantener identificadores estables con prefijo del emisor y sufijo único. No crear una clase por cliente sin una razón funcional. La base de datos del producto es la autoridad sobre sellos y canjes; Wallet es una proyección sincronizada.

Flujo: configurar programa → validar clase → crear o recuperar objeto → firmar JWT en servidor → ofrecer botón oficial de guardado → usuario guarda el pase. Crear un objeto no equivale a guardarlo en el dispositivo. No exponer claves privadas al navegador. Preferir referencias a recursos existentes en JWT para evitar enlaces excesivamente largos.

Fuentes: [Creación](https://developers.google.com/wallet/retail/loyalty-cards/use-cases/create), [Emisión web](https://developers.google.com/wallet/retail/loyalty-cards/web), [REST](https://developers.google.com/wallet/reference/rest), [LoyaltyClass](https://developers.google.com/wallet/reference/rest/v1/loyaltyclass), [LoyaltyObject](https://developers.google.com/wallet/reference/rest/v1/loyaltyobject).

## 2. Editor visual y correspondencia de campos

Una configuración normalizada debe alimentar tanto la vista previa como el adaptador REST. El comercio no debe editar JSON ni identificadores técnicos.

| Control del editor | Campo candidato | Alcance |
|---|---|---|
| Nombre del negocio | issuerName | Clase |
| Programa | programName | Clase |
| Logo | programLogo | Clase |
| Color | hexBackgroundColor | Clase |
| Imagen principal | heroImage | Clase u objeto, según necesidad |
| Titular | accountName | Objeto |
| Identificador visible | accountId | Objeto |
| Sellos restantes | loyaltyPoints.label / balance | Objeto |
| Recompensas disponibles | secondaryLoyaltyPoints | Objeto |
| Código escaneable | barcode | Objeto |
| Información adicional | textModulesData | Según alcance |
| Enlaces | linksModuleData | Según alcance |

Validar cada propiedad y sus requisitos contra REST antes de implementar. Los sellos restantes y recompensas son decisiones del producto, no tipos nativos independientes. No mostrar datos personales en códigos escaneables: usar identificadores opacos y autorización del servidor.

Usar classTemplateInfo para definir filas y referencias a campos. Distinguir cardTemplateOverride, detailsTemplateOverride, listTemplateOverride y cardBarcodeSectionDetails. Priorizar campos nativos; reservar módulos personalizados para información sin equivalente. No ofrecer posicionamiento libre como si fuera un lienzo HTML. La imagen hero es una región de imagen, no un fondo arbitrario detrás de todos los textos. Wallet controla tipografía, contraste y parte del renderizado. Comparar capturas de tarjetas reales con la vista previa; indicar que es aproximada.

Fuentes: [Personalización](https://developers.google.com/wallet/retail/loyalty-cards/use-cases/pass-customization), [Plantilla](https://developers.google.com/wallet/retail/loyalty-cards/resources/template), [Marca e imágenes](https://developers.google.com/wallet/retail/loyalty-cards/resources/brand-guidelines), [Enlaces](https://developers.google.com/wallet/retail/loyalty-cards/use-cases/link-from-loyalty-card).

## 3. Imágenes

Propuesta: carga táctil o arrastrar y soltar, validación de tipo real y tamaño, recorte con vista previa, almacenamiento de objetos y URL HTTPS recuperable por Google. No usar localhost ni URLs que requieran sesión. Versionar URLs cuando cambie una imagen; evitar borrar recursos aún referenciados. Validar proporciones y tamaños contra las guías de marca vigentes, no inventar límites de API. Separar imágenes públicas de datos privados. Probar errores de carga y conectividad.

## 4. Actualizaciones y consistencia

Cambiar clase afecta al conjunto de tarjetas asociado; cambiar objeto afecta al pase individual. Usar PATCH para cambios acotados y PUT solo cuando se controla la representación completa. Recuperar estado vigente antes de modificar colecciones; no asumir que PATCH agrega elementos a arrays. Implementar operaciones de negocio transaccionales, idempotencia, cola de sincronización y reintentos acotados. No revertir un canje confirmado solo por un fallo temporal de Wallet. Mostrar estado pendiente/error de sincronización al comercio.

Fuente: [Actualizaciones](https://developers.google.com/wallet/retail/loyalty-cards/use-cases/updates).

## 5. Mensajes y notificaciones

| Operación | Efecto |
|---|---|
| addMessage con TEXT | Mensaje asociado al pase sin solicitar push |
| addMessage con TEXT_AND_NOTIFY | Mensaje en detalles y solicitud de push |
| PATCH de datos sin solicitud de notificación | Sincronización de información |
| Actualización de campo admitido con notifyPreference | Puede provocar aviso de actualización |

La guía específica de Loyalty documenta tres avisos por pase en 24 horas para mensajes y avisos de actualización. No asumir cuotas independientes ni que todos los PATCH consumen cuota. Los avisos dependen de configuración del usuario y de Google. No presentar aceptación HTTP como entrega confirmada. Los campos admitidos incluyen programName, rewardsTier, secondaryRewardsTier y balances de puntos. Verificar enumeraciones y respuestas de error en REST.

Guardar historial administrativo separado. Definir vigencia y política de retención; comprobar Message.displayInterval y métodos de actualización antes de limpiar mensajes. Conservar datos permanentes y mensajes ajenos a la aplicación. No usar textModulesData como historial de comunicaciones. Registrar intentos, respuesta y motivo de fallo sin almacenar secretos. No reintentar automáticamente una notificación rechazada por cuota.

La FAQ general contiene una afirmación sobre falta de soporte de notificaciones redactadas por desarrolladores que debe interpretarse junto con la guía específica de Loyalty, que sí documenta los mecanismos anteriores. Validar mediante pruebas reales.

Proximidad: merchantLocations permite hasta diez ubicaciones por clase y diez por objeto según la guía específica. Google decide cuándo avisar; requiere permisos correspondientes. No equivale a seguimiento del cliente por el comercio.

SMS, RCS y correo son canales distintos; emitir un enlace de guardado por esos medios no implica que Wallet los envíe. Evaluar proveedores separados, consentimiento, bajas y costos. Teléfono obligatorio solo si existe necesidad justificada; correo opcional como propuesta inicial.

Fuentes: [Notificaciones](https://developers.google.com/wallet/retail/loyalty-cards/use-cases/trigger-push-notifications), [FAQ](https://developers.google.com/wallet/retail/loyalty-cards/resources/faq).

## 6. Entornos y seguridad

Distinguir modo demo del emisor Google (pases TEST ONLY y acceso de publicación) de simulaciones internas. Propuesta: un único flujo de aplicación, credenciales y datos aislados por entorno, adaptador real en desarrollo cuando esté configurado, mocks solo en pruebas explícitas. No intentar eludir cuotas externas. Documentar comando único de arranque según stack real, URL, migraciones y variables en .env.example sin secretos. Verificar permisos de cuenta de servicio, publicación y cuentas de prueba en consola. Aplicar autorización por comercio en cada operación; evitar acceso cruzado a objetos.

## 7. Validación y migración

- Inventariar rutas, adaptadores, clases y objetos existentes; no crear pases duplicados durante migración.
- Probar alta, guardado real, cambio de diseño compartido, sellos individuales, canje concurrente, recuperación de fallo y aislamiento entre comercios.
- Probar notificaciones habilitadas/deshabilitadas, cuota agotada, mensajes silenciosos y limpieza sin perder datos.
- Verificar logo, hero, color, código, vista principal y detalles en Android real.
- Registrar diferencias visuales y documentar las que Wallet controla.
- Hacer copia de seguridad, migración gradual y plan de reversión antes de eliminar rutas antiguas.

## 8. Referencias pendientes de revisión específica

Consultar [portal Loyalty](https://developers.google.com/wallet/retail/loyalty-cards), [codelab web](https://codelabs.developers.google.com/add-to-wallet-web), [ejemplos oficiales](https://github.com/google-wallet) y [notas de versión](https://developers.google.com/wallet/docs/release-notes). Verificar onboarding, autenticación, publicación, esquema REST de Message, callbacks de guardado/eliminación, Smart Tap, tarjetas vinculadas y ofertas antes de incorporarlos. Apple Wallet requiere un adaptador y documentación independientes; no asumir equivalencia de campos o notificaciones.

# Google Wallet API

API for issuers to save and manage Google Wallet Objects.

- [REST Resource: eventticketclass](https://developers.google.com/wallet/reference/rest.md.txt#eventticketclass)
- [REST Resource: eventticketobject](https://developers.google.com/wallet/reference/rest.md.txt#eventticketobject)
- [REST Resource: flightclass](https://developers.google.com/wallet/reference/rest.md.txt#flightclass)
- [REST Resource: flightobject](https://developers.google.com/wallet/reference/rest.md.txt#flightobject)
- [REST Resource: genericclass](https://developers.google.com/wallet/reference/rest.md.txt#genericclass)
- [REST Resource: genericobject](https://developers.google.com/wallet/reference/rest.md.txt#genericobject)
- [REST Resource: giftcardclass](https://developers.google.com/wallet/reference/rest.md.txt#giftcardclass)
- [REST Resource: giftcardobject](https://developers.google.com/wallet/reference/rest.md.txt#giftcardobject)
- [REST Resource: issuer](https://developers.google.com/wallet/reference/rest.md.txt#issuer)
- [REST Resource: jwt](https://developers.google.com/wallet/reference/rest.md.txt#jwt)
- [REST Resource: loyaltyclass](https://developers.google.com/wallet/reference/rest.md.txt#loyaltyclass)
- [REST Resource: loyaltyobject](https://developers.google.com/wallet/reference/rest.md.txt#loyaltyobject)
- [REST Resource: media](https://developers.google.com/wallet/reference/rest.md.txt#media)
- [REST Resource: offerclass](https://developers.google.com/wallet/reference/rest.md.txt#offerclass)
- [REST Resource: offerobject](https://developers.google.com/wallet/reference/rest.md.txt#offerobject)
- [REST Resource: permissions](https://developers.google.com/wallet/reference/rest.md.txt#permissions)
- [REST Resource: smarttap](https://developers.google.com/wallet/reference/rest.md.txt#smarttap)
- [REST Resource: transitclass](https://developers.google.com/wallet/reference/rest.md.txt#transitclass)
- [REST Resource: transitobject](https://developers.google.com/wallet/reference/rest.md.txt#transitobject)
- [REST Resource: walletobjects.v1.privateContent](https://developers.google.com/wallet/reference/rest.md.txt#walletobjects.v1.privateContent)

## Service: walletobjects.googleapis.com

To call this service, we recommend that you use the Google-provided [client libraries](https://cloud.google.com/apis/docs/client-libraries-explained). If your application needs to use your own libraries to call this service, use the following information when you make the API requests.

### Discovery document

A [Discovery Document](https://developers.google.com/discovery/v1/reference/apis.md.txt) is a machine-readable specification for describing and consuming REST APIs. It is used to build client libraries, IDE plugins, and other tools that interact with Google APIs. One service may provide multiple discovery documents. This service provides the following discovery document:

- <https://walletobjects.googleapis.com/$discovery/rest?version=v1>

### Service endpoint

A [service endpoint](https://cloud.google.com/apis/design/glossary#api_service_endpoint) is a base URL that specifies the network address of an API service. One service might have multiple service endpoints. This service has the following service endpoint and all URIs below are relative to this service endpoint:

- `https://walletobjects.googleapis.com`

## REST Resource: [eventticketclass](https://developers.google.com/wallet/reference/rest/v1/eventticketclass.md.txt)

| Methods ||
|---|---|
| `addmessage` | `POST /walletobjects/v1/eventTicketClass/{resourceId}/addMessage` Adds a message to the event ticket class referenced by the given class ID. |
| `get` | `GET /walletobjects/v1/eventTicketClass/{resourceId}` Returns the event ticket class with the given class ID. |
| `insert` | `POST /walletobjects/v1/eventTicketClass` Inserts an event ticket class with the given ID and properties. |
| `list` | `GET /walletobjects/v1/eventTicketClass` Returns a list of all event ticket classes for a given issuer ID. |
| `patch` | `PATCH /walletobjects/v1/eventTicketClass/{resourceId}` Updates the event ticket class referenced by the given class ID. |
| `update` | `PUT /walletobjects/v1/eventTicketClass/{resourceId}` Updates the event ticket class referenced by the given class ID. |

## REST Resource: [eventticketobject](https://developers.google.com/wallet/reference/rest/v1/eventticketobject.md.txt)

| Methods ||
|---|---|
| `addmessage` | `POST /walletobjects/v1/eventTicketObject/{resourceId}/addMessage` Adds a message to the event ticket object referenced by the given object ID. |
| `get` | `GET /walletobjects/v1/eventTicketObject/{resourceId}` Returns the event ticket object with the given object ID. |
| `insert` | `POST /walletobjects/v1/eventTicketObject` Inserts an event ticket object with the given ID and properties. |
| `list` | `GET /walletobjects/v1/eventTicketObject` Returns a list of all event ticket objects for a given issuer ID. |
| `modifylinkedofferobjects` | `POST /walletobjects/v1/eventTicketObject/{resourceId}/modifyLinkedOfferObjects` Modifies linked offer objects for the event ticket object with the given ID. |
| `patch` | `PATCH /walletobjects/v1/eventTicketObject/{resourceId}` Updates the event ticket object referenced by the given object ID. |
| `update` | `PUT /walletobjects/v1/eventTicketObject/{resourceId}` Updates the event ticket object referenced by the given object ID. |

## REST Resource: [flightclass](https://developers.google.com/wallet/reference/rest/v1/flightclass.md.txt)

| Methods ||
|---|---|
| `addmessage` | `POST /walletobjects/v1/flightClass/{resourceId}/addMessage` Adds a message to the flight class referenced by the given class ID. |
| `get` | `GET /walletobjects/v1/flightClass/{resourceId}` Returns the flight class with the given class ID. |
| `insert` | `POST /walletobjects/v1/flightClass` Inserts an flight class with the given ID and properties. |
| `list` | `GET /walletobjects/v1/flightClass` Returns a list of all flight classes for a given issuer ID. |
| `patch` | `PATCH /walletobjects/v1/flightClass/{resourceId}` Updates the flight class referenced by the given class ID. |
| `update` | `PUT /walletobjects/v1/flightClass/{resourceId}` Updates the flight class referenced by the given class ID. |

## REST Resource: [flightobject](https://developers.google.com/wallet/reference/rest/v1/flightobject.md.txt)

| Methods ||
|---|---|
| `addmessage` | `POST /walletobjects/v1/flightObject/{resourceId}/addMessage` Adds a message to the flight object referenced by the given object ID. |
| `get` | `GET /walletobjects/v1/flightObject/{resourceId}` Returns the flight object with the given object ID. |
| `insert` | `POST /walletobjects/v1/flightObject` Inserts an flight object with the given ID and properties. |
| `list` | `GET /walletobjects/v1/flightObject` Returns a list of all flight objects for a given issuer ID. |
| `patch` | `PATCH /walletobjects/v1/flightObject/{resourceId}` Updates the flight object referenced by the given object ID. |
| `update` | `PUT /walletobjects/v1/flightObject/{resourceId}` Updates the flight object referenced by the given object ID. |

## REST Resource: [genericclass](https://developers.google.com/wallet/reference/rest/v1/genericclass.md.txt)

| Methods ||
|---|---|
| `addmessage` | `POST /walletobjects/v1/genericClass/{resourceId}/addMessage` Adds a message to the generic class referenced by the given class ID. |
| `get` | `GET /walletobjects/v1/genericClass/{resourceId}` Returns the generic class with the given class ID. |
| `insert` | `POST /walletobjects/v1/genericClass` Inserts a generic class with the given ID and properties. |
| `list` | `GET /walletobjects/v1/genericClass` Returns a list of all generic classes for a given issuer ID. |
| `patch` | `PATCH /walletobjects/v1/genericClass/{resourceId}` Updates the generic class referenced by the given class ID. |
| `update` | `PUT /walletobjects/v1/genericClass/{resourceId}` Updates the Generic class referenced by the given class ID. |

## REST Resource: [genericobject](https://developers.google.com/wallet/reference/rest/v1/genericobject.md.txt)

| Methods ||
|---|---|
| `addmessage` | `POST /walletobjects/v1/genericObject/{resourceId}/addMessage` Adds a message to the generic object referenced by the given object ID. |
| `get` | `GET /walletobjects/v1/genericObject/{resourceId}` Returns the generic object with the given object ID. |
| `insert` | `POST /walletobjects/v1/genericObject` Inserts a generic object with the given ID and properties. |
| `list` | `GET /walletobjects/v1/genericObject` Returns a list of all generic objects for a given issuer ID. |
| `patch` | `PATCH /walletobjects/v1/genericObject/{resourceId}` Updates the generic object referenced by the given object ID. |
| `update` | `PUT /walletobjects/v1/genericObject/{resourceId}` Updates the generic object referenced by the given object ID. |

## REST Resource: [giftcardclass](https://developers.google.com/wallet/reference/rest/v1/giftcardclass.md.txt)

| Methods ||
|---|---|
| `addmessage` | `POST /walletobjects/v1/giftCardClass/{resourceId}/addMessage` Adds a message to the gift card class referenced by the given class ID. |
| `get` | `GET /walletobjects/v1/giftCardClass/{resourceId}` Returns the gift card class with the given class ID. |
| `insert` | `POST /walletobjects/v1/giftCardClass` Inserts an gift card class with the given ID and properties. |
| `list` | `GET /walletobjects/v1/giftCardClass` Returns a list of all gift card classes for a given issuer ID. |
| `patch` | `PATCH /walletobjects/v1/giftCardClass/{resourceId}` Updates the gift card class referenced by the given class ID. |
| `update` | `PUT /walletobjects/v1/giftCardClass/{resourceId}` Updates the gift card class referenced by the given class ID. |

## REST Resource: [giftcardobject](https://developers.google.com/wallet/reference/rest/v1/giftcardobject.md.txt)

| Methods ||
|---|---|
| `addmessage` | `POST /walletobjects/v1/giftCardObject/{resourceId}/addMessage` Adds a message to the gift card object referenced by the given object ID. |
| `get` | `GET /walletobjects/v1/giftCardObject/{resourceId}` Returns the gift card object with the given object ID. |
| `insert` | `POST /walletobjects/v1/giftCardObject` Inserts an gift card object with the given ID and properties. |
| `list` | `GET /walletobjects/v1/giftCardObject` Returns a list of all gift card objects for a given issuer ID. |
| `patch` | `PATCH /walletobjects/v1/giftCardObject/{resourceId}` Updates the gift card object referenced by the given object ID. |
| `update` | `PUT /walletobjects/v1/giftCardObject/{resourceId}` Updates the gift card object referenced by the given object ID. |

## REST Resource: [issuer](https://developers.google.com/wallet/reference/rest/v1/issuer.md.txt)

| Methods ||
|---|---|
| `get` | `GET /walletobjects/v1/issuer/{resourceId}` Returns the issuer with the given issuer ID. |
| `insert` | `POST /walletobjects/v1/issuer` Inserts an issuer with the given ID and properties. |
| `list` | `GET /walletobjects/v1/issuer` Returns a list of all issuers shared to the caller. |
| `patch` | `PATCH /walletobjects/v1/issuer/{resourceId}` Updates the issuer referenced by the given issuer ID. |
| `update` | `PUT /walletobjects/v1/issuer/{resourceId}` Updates the issuer referenced by the given issuer ID. |

## REST Resource: [jwt](https://developers.google.com/wallet/reference/rest/v1/jwt.md.txt)

| Methods ||
|---|---|
| `insert` | `POST /walletobjects/v1/jwt` Inserts the resources in the JWT. |
| `validate` | `POST /walletobjects/v1/jwt/validate` Checks that the JWT or JSON string in the request represents a valid pass to be saved. |

## REST Resource: [loyaltyclass](https://developers.google.com/wallet/reference/rest/v1/loyaltyclass.md.txt)

| Methods ||
|---|---|
| `addmessage` | `POST /walletobjects/v1/loyaltyClass/{resourceId}/addMessage` Adds a message to the loyalty class referenced by the given class ID. |
| `get` | `GET /walletobjects/v1/loyaltyClass/{resourceId}` Returns the loyalty class with the given class ID. |
| `insert` | `POST /walletobjects/v1/loyaltyClass` Inserts an loyalty class with the given ID and properties. |
| `list` | `GET /walletobjects/v1/loyaltyClass` Returns a list of all loyalty classes for a given issuer ID. |
| `patch` | `PATCH /walletobjects/v1/loyaltyClass/{resourceId}` Updates the loyalty class referenced by the given class ID. |
| `update` | `PUT /walletobjects/v1/loyaltyClass/{resourceId}` Updates the loyalty class referenced by the given class ID. |

## REST Resource: [loyaltyobject](https://developers.google.com/wallet/reference/rest/v1/loyaltyobject.md.txt)

| Methods ||
|---|---|
| `addmessage` | `POST /walletobjects/v1/loyaltyObject/{resourceId}/addMessage` Adds a message to the loyalty object referenced by the given object ID. |
| `get` | `GET /walletobjects/v1/loyaltyObject/{resourceId}` Returns the loyalty object with the given object ID. |
| `insert` | `POST /walletobjects/v1/loyaltyObject` Inserts an loyalty object with the given ID and properties. |
| `list` | `GET /walletobjects/v1/loyaltyObject` Returns a list of all loyalty objects for a given issuer ID. |
| `modifylinkedofferobjects` | `POST /walletobjects/v1/loyaltyObject/{resourceId}/modifyLinkedOfferObjects` Modifies linked offer objects for the loyalty object with the given ID. |
| `patch` | `PATCH /walletobjects/v1/loyaltyObject/{resourceId}` Updates the loyalty object referenced by the given object ID. |
| `update` | `PUT /walletobjects/v1/loyaltyObject/{resourceId}` Updates the loyalty object referenced by the given object ID. |

## REST Resource: [media](https://developers.google.com/wallet/reference/rest/v1/media.md.txt)

| Methods ||
|---|---|
| `download` | `GET /walletobjects/v1/transitObject/{resourceId}/downloadRotatingBarcodeValues` Downloads rotating barcode values for the transit object referenced by the given object ID. |
| `upload` | `POST /walletobjects/v1/transitObject/{resourceId}/uploadRotatingBarcodeValues` `POST /upload/walletobjects/v1/transitObject/{resourceId}/uploadRotatingBarcodeValues` Uploads rotating barcode values for the transit object referenced by the given object ID. |

## REST Resource: [offerclass](https://developers.google.com/wallet/reference/rest/v1/offerclass.md.txt)

| Methods ||
|---|---|
| `addmessage` | `POST /walletobjects/v1/offerClass/{resourceId}/addMessage` Adds a message to the offer class referenced by the given class ID. |
| `get` | `GET /walletobjects/v1/offerClass/{resourceId}` Returns the offer class with the given class ID. |
| `insert` | `POST /walletobjects/v1/offerClass` Inserts an offer class with the given ID and properties. |
| `list` | `GET /walletobjects/v1/offerClass` Returns a list of all offer classes for a given issuer ID. |
| `patch` | `PATCH /walletobjects/v1/offerClass/{resourceId}` Updates the offer class referenced by the given class ID. |
| `update` | `PUT /walletobjects/v1/offerClass/{resourceId}` Updates the offer class referenced by the given class ID. |

## REST Resource: [offerobject](https://developers.google.com/wallet/reference/rest/v1/offerobject.md.txt)

| Methods ||
|---|---|
| `addmessage` | `POST /walletobjects/v1/offerObject/{resourceId}/addMessage` Adds a message to the offer object referenced by the given object ID. |
| `get` | `GET /walletobjects/v1/offerObject/{resourceId}` Returns the offer object with the given object ID. |
| `insert` | `POST /walletobjects/v1/offerObject` Inserts an offer object with the given ID and properties. |
| `list` | `GET /walletobjects/v1/offerObject` Returns a list of all offer objects for a given issuer ID. |
| `patch` | `PATCH /walletobjects/v1/offerObject/{resourceId}` Updates the offer object referenced by the given object ID. |
| `update` | `PUT /walletobjects/v1/offerObject/{resourceId}` Updates the offer object referenced by the given object ID. |

## REST Resource: [permissions](https://developers.google.com/wallet/reference/rest/v1/permissions.md.txt)

| Methods ||
|---|---|
| `get` | `GET /walletobjects/v1/permissions/{resourceId}` Returns the permissions for the given issuer id. |
| `update` | `PUT /walletobjects/v1/permissions/{resourceId}` Updates the permissions for the given issuer. |

## REST Resource: [smarttap](https://developers.google.com/wallet/reference/rest/v1/smarttap.md.txt)

| Methods ||
|---|---|
| `insert` | `POST /walletobjects/v1/smartTap` Inserts the smart tap. |

## REST Resource: [transitclass](https://developers.google.com/wallet/reference/rest/v1/transitclass.md.txt)

| Methods ||
|---|---|
| `addmessage` | `POST /walletobjects/v1/transitClass/{resourceId}/addMessage` Adds a message to the transit class referenced by the given class ID. |
| `get` | `GET /walletobjects/v1/transitClass/{resourceId}` Returns the transit class with the given class ID. |
| `insert` | `POST /walletobjects/v1/transitClass` Inserts a transit class with the given ID and properties. |
| `list` | `GET /walletobjects/v1/transitClass` Returns a list of all transit classes for a given issuer ID. |
| `patch` | `PATCH /walletobjects/v1/transitClass/{resourceId}` Updates the transit class referenced by the given class ID. |
| `update` | `PUT /walletobjects/v1/transitClass/{resourceId}` Updates the transit class referenced by the given class ID. |

## REST Resource: [transitobject](https://developers.google.com/wallet/reference/rest/v1/transitobject.md.txt)

| Methods ||
|---|---|
| `addmessage` | `POST /walletobjects/v1/transitObject/{resourceId}/addMessage` Adds a message to the transit object referenced by the given object ID. |
| `get` | `GET /walletobjects/v1/transitObject/{resourceId}` Returns the transit object with the given object ID. |
| `insert` | `POST /walletobjects/v1/transitObject` Inserts an transit object with the given ID and properties. |
| `list` | `GET /walletobjects/v1/transitObject` Returns a list of all transit objects for a given issuer ID. |
| `patch` | `PATCH /walletobjects/v1/transitObject/{resourceId}` Updates the transit object referenced by the given object ID. |
| `update` | `PUT /walletobjects/v1/transitObject/{resourceId}` Updates the transit object referenced by the given object ID. |

## REST Resource: [walletobjects.v1.privateContent](https://developers.google.com/wallet/reference/rest/v1/walletobjects.v1.privateContent.md.txt)

| Methods ||
|---|---|
| `setPassUpdateNotice` | `POST /walletobjects/v1/privateContent/setPassUpdateNotice` Provide Google with information about awaiting private pass update. |

# REST Resource: loyaltyclass

- [Resource: LoyaltyClass](https://developers.google.com/wallet/reference/rest/v1/loyaltyclass.md.txt#LoyaltyClass)
  - [JSON representation](https://developers.google.com/wallet/reference/rest/v1/loyaltyclass.md.txt#LoyaltyClass.SCHEMA_REPRESENTATION)
  - [DiscoverableProgram](https://developers.google.com/wallet/reference/rest/v1/loyaltyclass.md.txt#LoyaltyClass.DiscoverableProgram)
    - [JSON representation](https://developers.google.com/wallet/reference/rest/v1/loyaltyclass.md.txt#LoyaltyClass.DiscoverableProgram.SCHEMA_REPRESENTATION)
  - [DiscoverableProgramMerchantSignupInfo](https://developers.google.com/wallet/reference/rest/v1/loyaltyclass.md.txt#LoyaltyClass.DiscoverableProgramMerchantSignupInfo)
    - [JSON representation](https://developers.google.com/wallet/reference/rest/v1/loyaltyclass.md.txt#LoyaltyClass.DiscoverableProgramMerchantSignupInfo.SCHEMA_REPRESENTATION)
  - [SharedDataType](https://developers.google.com/wallet/reference/rest/v1/loyaltyclass.md.txt#LoyaltyClass.SharedDataType)
  - [DiscoverableProgramMerchantSigninInfo](https://developers.google.com/wallet/reference/rest/v1/loyaltyclass.md.txt#LoyaltyClass.DiscoverableProgramMerchantSigninInfo)
    - [JSON representation](https://developers.google.com/wallet/reference/rest/v1/loyaltyclass.md.txt#LoyaltyClass.DiscoverableProgramMerchantSigninInfo.SCHEMA_REPRESENTATION)
  - [State](https://developers.google.com/wallet/reference/rest/v1/loyaltyclass.md.txt#LoyaltyClass.State)
- [Methods](https://developers.google.com/wallet/reference/rest/v1/loyaltyclass.md.txt#METHODS_SUMMARY)

## Resource: LoyaltyClass

| JSON representation |
|---|
| ``` { "kind": string, "programName": string, "programLogo": { object (`Image`) }, "accountNameLabel": string, "accountIdLabel": string, "rewardsTierLabel": string, "rewardsTier": string, "localizedProgramName": { object (`LocalizedString`) }, "localizedAccountNameLabel": { object (`LocalizedString`) }, "localizedAccountIdLabel": { object (`LocalizedString`) }, "localizedRewardsTierLabel": { object (`LocalizedString`) }, "localizedRewardsTier": { object (`LocalizedString`) }, "secondaryRewardsTierLabel": string, "localizedSecondaryRewardsTierLabel": { object (`LocalizedString`) }, "secondaryRewardsTier": string, "localizedSecondaryRewardsTier": { object (`LocalizedString`) }, "discoverableProgram": { object (`DiscoverableProgram`) }, "classTemplateInfo": { object (`ClassTemplateInfo`) }, "id": string, "version": string, "issuerName": string, "messages": [ { object (`Message`) } ], "allowMultipleUsersPerObject": boolean, "homepageUri": { object (`Uri`) }, "locations": [ { object (`LatLongPoint`) } ], "reviewStatus": enum (`ReviewStatus`), "review": { object (`Review`) }, "infoModuleData": { object (`InfoModuleData`) }, "imageModulesData": [ { object (`ImageModuleData`) } ], "textModulesData": [ { object (`TextModuleData`) } ], "linksModuleData": { object (`LinksModuleData`) }, "redemptionIssuers": [ string ], "countryCode": string, "heroImage": { object (`Image`) }, "wordMark": { object (`Image`) }, "enableSmartTap": boolean, "hexBackgroundColor": string, "localizedIssuerName": { object (`LocalizedString`) }, "multipleDevicesAndHoldersAllowedStatus": enum (`MultipleDevicesAndHoldersAllowedStatus`), "callbackOptions": { object (`CallbackOptions`) }, "securityAnimation": { object (`SecurityAnimation`) }, "viewUnlockRequirement": enum (`ViewUnlockRequirement`), "wideProgramLogo": { object (`Image`) }, "notifyPreference": enum (`NotificationSettingsForUpdates`), "appLinkData": { object (`AppLinkData`) }, "valueAddedModuleData": [ { object (`ValueAddedModuleData`) } ], "merchantLocations": [ { object (`MerchantLocation`) } ] } ``` |

| Fields ||
|---|---|
| `kind (deprecated)` | `string` > [!WARNING] > This item is deprecated! Identifies what kind of resource this is. Value: the fixed string `"walletobjects#loyaltyClass"`. |
| `programName` | `string` Required. The program name, such as "Adam's Apparel". The app may display an ellipsis after the first 20 characters to ensure full string is displayed on smaller screens. |
| `programLogo` | ``object (`Image`)`` Required. The logo of the loyalty program or company. This logo is displayed in both the details and list views of the app. |
| `accountNameLabel` | `string` The account name label, such as "Member Name." Recommended maximum length is 15 characters to ensure full string is displayed on smaller screens. |
| `accountIdLabel` | `string` The account ID label, such as "Member ID." Recommended maximum length is 15 characters to ensure full string is displayed on smaller screens. |
| `rewardsTierLabel` | `string` The rewards tier label, such as "Rewards Tier." Recommended maximum length is 9 characters to ensure full string is displayed on smaller screens. |
| `rewardsTier` | `string` The rewards tier, such as "Gold" or "Platinum." Recommended maximum length is 7 characters to ensure full string is displayed on smaller screens. |
| `localizedProgramName` | ``object (`LocalizedString`)`` Translated strings for the programName. The app may display an ellipsis after the first 20 characters to ensure full string is displayed on smaller screens. |
| `localizedAccountNameLabel` | ``object (`LocalizedString`)`` Translated strings for the accountNameLabel. Recommended maximum length is 15 characters to ensure full string is displayed on smaller screens. |
| `localizedAccountIdLabel` | ``object (`LocalizedString`)`` Translated strings for the accountIdLabel. Recommended maximum length is 15 characters to ensure full string is displayed on smaller screens. |
| `localizedRewardsTierLabel` | ``object (`LocalizedString`)`` Translated strings for the rewardsTierLabel. Recommended maximum length is 9 characters to ensure full string is displayed on smaller screens. |
| `localizedRewardsTier` | ``object (`LocalizedString`)`` Translated strings for the rewardsTier. Recommended maximum length is 7 characters to ensure full string is displayed on smaller screens. |
| `secondaryRewardsTierLabel` | `string` The secondary rewards tier label, such as "Rewards Tier." |
| `localizedSecondaryRewardsTierLabel` | ``object (`LocalizedString`)`` Translated strings for the secondaryRewardsTierLabel. |
| `secondaryRewardsTier` | `string` The secondary rewards tier, such as "Gold" or "Platinum." |
| `localizedSecondaryRewardsTier` | ``object (`LocalizedString`)`` Translated strings for the secondaryRewardsTier. |
| `discoverableProgram` | ``object (`DiscoverableProgram`)`` Information about how the class may be discovered and instantiated from within the Google Pay app. |
| `classTemplateInfo` | ``object (`ClassTemplateInfo`)`` Template information about how the class should be displayed. If unset, Google will fallback to a default set of fields to display. |
| `id` | `string` Required. The unique identifier for a class. This ID must be unique across all classes from an issuer. This value should follow the format <var translate="no">issuer ID</var>.<var translate="no">identifier</var> where the former is issued by Google and latter is chosen by you. Your unique identifier should only include alphanumeric characters, '.', '_', or '-'. |
| `version (deprecated)` | `string (int64 format)` > [!WARNING] > This item is deprecated! Deprecated |
| `issuerName` | `string` Required. The issuer name. Recommended maximum length is 20 characters to ensure full string is displayed on smaller screens. |
| `messages[]` | ``object (`Message`)`` An array of messages displayed in the app. All users of this object will receive its associated messages. The maximum number of these fields is 10. |
| `allowMultipleUsersPerObject (deprecated)` | `boolean` > [!WARNING] > This item is deprecated! Deprecated. Use `multipleDevicesAndHoldersAllowedStatus` instead. |
| `homepageUri` | ``object (`Uri`)`` The URI of your application's home page. Populating the URI in this field results in the exact same behavior as populating an URI in linksModuleData (when an object is rendered, a link to the homepage is shown in what would usually be thought of as the linksModuleData section of the object). |
| `locations[] (deprecated)` | ``object (`LatLongPoint`)`` > [!WARNING] > This item is deprecated! Note: This field is currently not supported to trigger geo notifications. |
| `reviewStatus` | ``enum (`ReviewStatus`)`` Required. The status of the class. This field can be set to `draft` or `underReview` using the insert, patch, or update API calls. Once the review state is changed from `draft` it may not be changed back to `draft`. You should keep this field to `draft` when the class is under development. A `draft` class cannot be used to create any object. You should set this field to `underReview` when you believe the class is ready for use. The platform will automatically set this field to `approved` and it can be immediately used to create or migrate objects. When updating an already `approved` class you should keep setting this field to `underReview`. |
| `review` | ``object (`Review`)`` The review comments set by the platform when a class is marked `approved` or `rejected`. |
| `infoModuleData (deprecated)` | ``object (`InfoModuleData`)`` > [!WARNING] > This item is deprecated! Deprecated. Use textModulesData instead. |
| `imageModulesData[]` | ``object (`ImageModuleData`)`` Image module data. The maximum number of these fields displayed is 1 from object level and 1 for class object level. |
| `textModulesData[]` | ``object (`TextModuleData`)`` Text module data. If text module data is also defined on the class, both will be displayed. The maximum number of these fields displayed is 10 from the object and 10 from the class. |
| `linksModuleData` | ``object (`LinksModuleData`)`` Links module data. If links module data is also defined on the object, both will be displayed. |
| `redemptionIssuers[]` | `string (int64 format)` Identifies which redemption issuers can redeem the pass over Smart Tap. Redemption issuers are identified by their issuer ID. Redemption issuers must have at least one Smart Tap key configured. The `enableSmartTap` and one of object level `smartTapRedemptionValue`, barcode.value`, or`accountId\` fields must also be set up correctly in order for a pass to support Smart Tap. |
| `countryCode` | `string` Country code used to display the card's country (when the user is not in that country), as well as to display localized content when content is not available in the user's locale. |
| `heroImage` | ``object (`Image`)`` Optional banner image displayed on the front of the card. If none is present, nothing will be displayed. The image will display at 100% width. |
| `wordMark (deprecated)` | ``object (`Image`)`` > [!WARNING] > This item is deprecated! Deprecated. |
| `enableSmartTap` | `boolean` Identifies whether this class supports Smart Tap. The `redemptionIssuers` and one of object level `smartTapRedemptionLevel`, barcode.value`, or `accountId\` fields must also be set up correctly in order for a pass to support Smart Tap. |
| `hexBackgroundColor` | `string` The background color for the card. If not set the dominant color of the hero image is used, and if no hero image is set, the dominant color of the logo is used. The format is #<var translate="no">rrggbb</var> where <var translate="no">rrggbb</var> is a hex RGB triplet, such as `#ffcc00`. You can also use the shorthand version of the RGB triplet which is #<var translate="no">rgb</var>, such as `#fc0`. |
| `localizedIssuerName` | ``object (`LocalizedString`)`` Translated strings for the issuerName. Recommended maximum length is 20 characters to ensure full string is displayed on smaller screens. |
| `multipleDevicesAndHoldersAllowedStatus` | ``enum (`MultipleDevicesAndHoldersAllowedStatus`)`` Identifies whether multiple users and devices will save the same object referencing this class. |
| `callbackOptions` | ``object (`CallbackOptions`)`` Callback options to be used to call the issuer back for every save/delete of an object for this class by the end-user. All objects of this class are eligible for the callback. |
| `securityAnimation` | ``object (`SecurityAnimation`)`` Optional information about the security animation. If this is set a security animation will be rendered on pass details. |
| `viewUnlockRequirement` | ``enum (`ViewUnlockRequirement`)`` View Unlock Requirement options for the loyalty card. |
| `wideProgramLogo` | ``object (`Image`)`` The wide logo of the loyalty program or company. When provided, this will be used in place of the program logo in the top left of the card view. |
| `notifyPreference` | ``enum (`NotificationSettingsForUpdates`)`` Whether or not field updates to this class should trigger notifications. When set to NOTIFY, we will attempt to trigger a field update notification to users. These notifications will only be sent to users if the field is part of an allowlist. If not specified, no notification will be triggered. This setting is ephemeral and needs to be set with each PATCH or UPDATE request, otherwise a notification will not be triggered. |
| `appLinkData` | ``object (`AppLinkData`)`` Optional app or website link that will be displayed as a button on the front of the pass. If AppLinkData is provided for the corresponding object that will be used instead. |
| `valueAddedModuleData[]` | ``object (`ValueAddedModuleData`)`` Optional value added module data. Maximum of ten on the class. For a pass only ten will be displayed, prioritizing those from the object. |
| `merchantLocations[]` | ``object (`MerchantLocation`)`` Merchant locations. There is a maximum of ten on the class. Any additional MerchantLocations added beyond the 10 will be rejected. These locations will trigger a notification when a user enters within a Google-set radius of the point. This field replaces the deprecated LatLongPoints. |

### DiscoverableProgram

Information about how a class may be discovered and instantiated from within the Google Wallet app. This is done by searching for a loyalty or gift card program and scanning or manually entering.

| JSON representation |
|---|
| ``` { "merchantSignupInfo": { object (`DiscoverableProgramMerchantSignupInfo`) }, "merchantSigninInfo": { object (`DiscoverableProgramMerchantSigninInfo`) }, "state": enum (`State`) } ``` |

| Fields ||
|---|---|
| `merchantSignupInfo` | ``object (`DiscoverableProgramMerchantSignupInfo`)`` Information about the ability to signup and add a valuable for this program through a merchant site. Used when MERCHANT_HOSTED_SIGNUP is enabled. |
| `merchantSigninInfo` | ``object (`DiscoverableProgramMerchantSigninInfo`)`` Information about the ability to signin and add a valuable for this program through a merchant site. Used when MERCHANT_HOSTED_SIGNIN is enabled. |
| `state` | ``enum (`State`)`` Visibility state of the discoverable program. |

### DiscoverableProgramMerchantSignupInfo

Information about the merchant hosted signup flow for a program.

| JSON representation |
|---|
| ``` { "signupWebsite": { object (`Uri`) }, "signupSharedDatas": [ enum (`SharedDataType`) ] } ``` |

| Fields ||
|---|---|
| `signupWebsite` | ``object (`Uri`)`` The URL to direct the user to for the merchant's signup site. |
| `signupSharedDatas[]` | ``enum (`SharedDataType`)`` User data that is sent in a POST request to the signup website URL. This information is encoded and then shared so that the merchant's website can prefill fields used to enroll the user for the discoverable program. |

### SharedDataType

| Enums ||
|---|---|
| `SHARED_DATA_TYPE_UNSPECIFIED` |   |
| `FIRST_NAME` |   |
| `LAST_NAME` |   |
| `STREET_ADDRESS` | single line address field |
| `ADDRESS_LINE_1` | multi line address fields |
| `ADDRESS_LINE_2` |   |
| `ADDRESS_LINE_3` |   |
| `CITY` |   |
| `STATE` |   |
| `ZIPCODE` |   |
| `COUNTRY` |   |
| `EMAIL` |   |
| `PHONE` |   |

### DiscoverableProgramMerchantSigninInfo

Information about the merchant hosted signin flow for a program.

| JSON representation |
|---|
| ``` { "signinWebsite": { object (`Uri`) } } ``` |

| Fields ||
|---|---|
| `signinWebsite` | ``object (`Uri`)`` The URL to direct the user to for the merchant's signin site. |

### State

| Enums ||
|---|---|
| `STATE_UNSPECIFIED` |   |
| `TRUSTED_TESTERS` | Visible only to testers that have access to issuer account. |
| `trustedTesters` | Legacy alias for `TRUSTED_TESTERS`. Deprecated. > [!WARNING] > This item is deprecated! |
| `LIVE` | Visible to all. |
| `live` | Legacy alias for `LIVE`. Deprecated. > [!WARNING] > This item is deprecated! |
| `DISABLED` | Not visible. |
| `disabled` | Legacy alias for `DISABLED`. Deprecated. > [!WARNING] > This item is deprecated! |

| ## Methods ||
|---|---|
| ### `addmessage` | Adds a message to the loyalty class referenced by the given class ID. |
| ### `get` | Returns the loyalty class with the given class ID. |
| ### `insert` | Inserts an loyalty class with the given ID and properties. |
| ### `list` | Returns a list of all loyalty classes for a given issuer ID. |
| ### `patch` | Updates the loyalty class referenced by the given class ID. |
| ### `update` | Updates the loyalty class referenced by the given class ID. |
