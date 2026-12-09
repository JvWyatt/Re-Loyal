# Programas renovables, editor visual y comunicaciones

Estado: **propuesta aprobada; alcance inicial implementado**.
Revisión: 8 de diciembre de 2026. Base: monolito Flask/Jinja/SQLite actual.

> **Nota de cierre:** las secciones 1–9 conservan el diagnóstico y las alternativas
> del momento de la propuesta. El alcance entregado y sus límites figuran en la
> sección 10 y en los README; este análisis histórico no debe leerse como descripción
> literal de cada comportamiento vigente. La implementación no migró la DB operativa
> ni envió operaciones reales a Google o proveedores push.

## 1. Diagnóstico concreto

| Área | Estado comprobado | Consecuencia |
|---|---|---|
| Meta | `PlatformService.publish()` rechaza cambiarla con tarjetas emitidas | Restricción interna, no de Google |
| Recompensa | Texto compartido del programa; sin derecho ganado independiente | Publicar otra recompensa puede cambiar la descripción de un premio ya conseguido |
| Ciclos | Nuevo ciclo solo después del canje; conserva la meta de la tarjeta | No sirve aún para temporadas con nuevas condiciones o premios pendientes de temporadas anteriores |
| Versiones | `program_versions` guarda diseño, sin asociación económica por ciclo ni fecha de vigencia | No basta para proteger las condiciones de cada cliente |
| Promociones | No hay calendario/recurrencia de promociones de fidelización | `wallet_campaigns` son mensajes, no promociones comerciales |
| Editor | Preview compartido con REST, pero controles verticales y tres filas de campos fijas | Existe base reutilizable, falta interacción compacta |
| Detalles | `information_fields()` activa cinco módulos por defecto; saldo también existe en campos nativos | Duplicación y saturación |
| Mensajes | `TEXT_AND_NOTIFY` y `TEXT`; se retiran propios anteriores, pero queda el último sin caducidad | No equivale a push independiente ni a contenido transitorio |
| Sellos gráficos | Hay renderizador Pillow histórico; sync actual no envía arte de progreso por objeto | Tener PNG web no demuestra sellos gráficos en Wallet |
| Inscripción | Nombre y teléfono; no existe email en cards | Hace falta campo nullable y propósito de contacto explícito |
| Clientes | Lista y composición masiva mezcladas; editar se limita al perfil del titular | Falta ficha de gestión con permisos y edición auditada |

No hay literal «Gol 3» en las fuentes revisadas. No se atribuye a un campo específico
sin comprobarlo: puede ser configuración, un módulo, un mensaje o una publicación
anterior en Google. Identificar origen/ID antes de retirar contenido; nunca borrar
todos los módulos o mensajes para limpiar una tarjeta de prueba.

## 2. Programa permanente y promociones versionadas

### Modelo recomendado

Separar cuatro conceptos, sin crear otra aplicación:

1. **Membresía/tarjeta permanente:** cliente, teléfono, acceso, ID, QR y objeto Wallet.
2. **Promoción/versionado de condiciones:** meta, recompensa, condiciones, vigencia,
   zona horaria y política de transición; una versión publicada es inmutable.
3. **Ciclo de progreso:** ligado a una versión concreta de condiciones. Cerrarlo
   no elimina los movimientos originales.
4. **Recompensa ganada:** derecho independiente con snapshot del premio y estado
   pendiente/canjeado/caducado. No cambia por publicar otro premio.

Así se conserva la inscripción y el mismo objeto de Google aunque cambien las
promociones. El negocio no administra LoyaltyClass/LoyaltyObject ni JSON.

### Políticas de transición

| Política | Ejemplo: 6 de 7 sellos por hamburguesa → pizza de 10 | Recomendación |
|---|---|---|
| Respetar ciclo en curso | Completar la hamburguesa con las condiciones anteriores; siguiente ciclo: pizza | Predeterminada para programas continuos; requiere honrar la oferta anterior |
| Trasladar sellos | Pasar a 6 de 10 de la pizza | Opt-in para transición inmediata; conserva unidades pero cambia distancia y recompensa |
| Conversión proporcional | 6/7 a aproximadamente 8,57/10 | No incluir inicialmente: exige redondeo y puede crear ventajas/pérdidas arbitrarias |
| Reiniciar progreso | Nuevo ciclo a cero, con archivo del anterior y motivo | Acción separada, explícita, nunca efecto lateral de editar el diseño |

Si una meta nueva es menor que el saldo trasladado, la confirmación debe explicar
qué premio se gana y qué ocurre con el excedente. No descartar unidades silenciosamente:
aplicar la política aprobada de crédito/arrastre con registro trazable.

Un premio ganado no se convierte de hamburguesa a pizza por un cambio posterior.
Mantenerlo permite participar en la promoción nueva aunque aún no lo haya canjeado;
esto exige superar el booleano actual `redeemed` y proyectar el número real de premios
pendientes en Wallet. No afirmar que esa capacidad ya existe.

### Reinicios seguros

- Reinicio individual o de una selección, con motivo, revisión de alcance y confirmación.
- Separar reinicio de ciclo, corrección de un movimiento y eliminación del cliente.
- Preservar historial, identidad y premios ganados. No usar DELETE/reinscripción.
- Vista previa de impacto: tarjetas afectadas, progreso anterior/nuevo, derechos
  conservados, excedentes y fecha de aplicación.
- Si cambió una tarjeta desde la revisión, actualizar el cálculo antes de confirmar.
- Operación idempotente por transición/tarjeta; cambios y jobs en la misma transacción.
  La caída de Google no revierte ni duplica la operación local.
- Un reinicio no permite saltarse el límite diario existente.

### Temporales y recurrentes

Estados: borrador → programada → activa → finalizada; pausa/cancelación diferenciadas.
Definir por separado inicio, fin de acumulación y plazo de canje. Finalizar una
promoción no debe revocar la membresía ni los premios ya ganados.

Para temporadas mensuales, cada ocurrencia tiene ID y condiciones inmutables;
«renovar» crea la siguiente ocurrencia, no sobrescribe el mes anterior. Utilizar
calendario y zona IANA del comercio, no sumar siempre treinta días. Guardar instantes
UTC y evaluar elegibilidad en servidor, incluso si el worker despierta tarde.

La programación reutiliza worker/outbox: límites temporales autoritativos en el
caso de uso y transiciones recuperables/idempotentes. No introducir Redis/Celery
por defecto ni ejecutar reinicios históricos al instalar una migración.

Para la oferta de un mes debe elegirse si «finalizada» significa no admitir nuevos
ciclos, detener acumulación con traslado, o permitir terminar durante una gracia.
No ocultar esa decisión bajo un único selector de fecha. Sin caducidad aceptada,
no inventar una fecha de pérdida de premios existentes.

### Proyección a Wallet

Conservar clase e ID de objeto existentes. Mantener identidad visual general en
la clase; datos económicos de la promoción/ciclo en cada objeto. Esto evita que
clientes que están terminando promociones diferentes reciban el premio nuevo por
un cambio compartido. Una sola clase no debe contener condiciones contradictorias
con los ciclos que protege cada objeto.

No usar `validTimeInterval`/EXPIRED de la tarjeta para finalizar una promoción
mensual: ese intervalo afecta a la validez del pase permanente. Tampoco modificar
`classId` o emitir otro objeto como supuesto requisito de renovación.

Gamificación inicial: sello obtenido/pendiente, siguiente hito y recompensa ganada.
Opcionalmente logros por ciclos, sin modificar el valor económico del saldo. Evitar
rankings públicos, urgencia falsa y penalizaciones no comunicadas.

## 3. Editor compacto, no otro formulario largo

Mantener Jinja, componentes y mapper únicos; no incorporar un frontend independiente.

### Distribución

- **Diseño:** bloque único de identidad (logo tocable para cargar, negocio, nombre
  de tarjeta opcionalmente distinto); círculos de color con selección/contraste y
  un círculo «personalizado». Selector nativo/hex solo cuando se necesita.
- **Promoción:** recompensa, meta, calendario y condiciones; los cambios económicos
  abren revisión de impacto antes de publicarse.
- **Avanzado:** añadir campos, imágenes y orden permitido por la plantilla.

Escritorio: preview central/permanente y un inspector compacto de la sección
seleccionada. Móvil: preview compacto arriba, pestañas cortas y un panel de controles
a la vez; abrir el pase completo con una acción explícita. Adaptar teclado y alturas,
sin tapar Guardar/Publicar con la navegación inferior.

Tocar una región selecciona su configuración; no ofrecer arrastre libre de elementos
que Google no reproduce. Diferenciar vista «Frente» y «Detalles», mostrar el destino
real del campo y conservar ejemplos ficticios. No usar una captura web como promesa
de equivalencia píxel a píxel con Google Wallet.

Usar la identidad del negocio desde una sola fuente; no pedir subir otro logo para
el perfil. Guardar borrador no cambia el pase; publicar mantiene ese límite explícito.
Conservar avisos de cambios sin guardar y estados de carga/error, sin párrafos repetidos.

## 4. Contenido esencial y ampliación progresiva

Por defecto: identidad, titular, código/QR, progreso, recompensa vigente y premios
disponibles, sin duplicar la misma información en varios módulos. Una descripción
larga del negocio, condiciones completas y textos personalizados no deben aparecer
automáticamente como contenido expandido de Wallet.

- Condiciones y su aceptación pertenecen a la versión comercial/inscripción; no se
  eliminan de la plataforma por no mostrarlas en Wallet.
- Descripción de marketing opcional, no requisito para poder crear una tarjeta.
- «Añadir elemento» crea solo una fila/elemento. No mostrar tres filas vacías.
- Elementos con ID estable, título/valor, ámbito y posición admitida. Reordenar no
  cambia su identidad. Cambiar `custom_0/custom_1` por IDs estables con compatibilidad.
- Retirar solo módulos propios confirmados; no destruir contenido ajeno ni datos
  personalizados existentes al cambiar el valor predeterminado.
- En tarjetas existentes, ofrecer limpieza con vista previa/publicación explícita;
  no publicar vaciados masivos como parte de una migración.

Los mensajes son `messages`, no `textModulesData`. Reducir casillas del editor no
resuelve por sí mismo los mensajes visibles; hay que tratar cada tipo de contenido.

## 5. Notificaciones: lo que sí ofrece Google

Consulta pública contrastada con REST Discovery revisión **20261208**.

| Mecanismo | Contenido en el pase | Push | Texto controlado por |
|---|---|---|---|
| PATCH normal | Actualiza campos reales | No se solicita | Negocio en campos; renderizado Google |
| PATCH con NOTIFY_ON_UPDATE | No añade mensaje | Solicitud para campos admitidos | Google |
| addMessage TEXT | Añade mensaje en detalles | No se solicita | Negocio |
| addMessage TEXT_AND_NOTIFY | Añade mensaje en detalles | Solicitud de aviso | Mensaje del negocio; aviso mostrado por Google |
| Push propio de la PWA | No modifica Wallet | Canal web separado | Plataforma, según navegador |

### Conclusión para el requisito solicitado

No se encontró un endpoint Loyalty de **push arbitrario independiente y sin mensaje**.
TEXT_AND_NOTIFY no cumple ese requisito estricto: Google documenta que añade el
mensaje a los detalles. No prometer corregirlo con una configuración o permiso FCM.

Recomendación: usar avisos nativos solo para eventos relevantes de progreso o premio,
con cambios reales en `loyaltyPoints.balance`/`secondaryLoyaltyPoints.balance`; resto
de actualizaciones silenciosas. La lista también contempla programName y tiers,
pero no cambiarlos artificialmente para simular una campaña publicitaria.

Para textos comerciales libres hay dos decisiones diferentes:

1. **Aceptar mensaje temporal:** `displayInterval` con fin explícito, plazo ligado a
   su utilidad y limpieza posterior dirigida por ID/contenido propios. El mensaje
   existe durante su vigencia; ocultarlo al vencer no equivale a borrarlo del array.
   No garantiza un push «sin contenido» ni lectura antes de desaparecer. No retirarlo
   inmediatamente para intentar simular push: puede romper el recorrido «Ver mensaje».
2. **Exigir cero mensajes en Wallet:** no usar addMessage para ese contenido.
   Evaluar Web Push de la PWA como ampliación explícita de alcance, no disfrazarlo
   como notificación nativa de Google Wallet ni implementarlo sin aprobación.

La política anterior de conservar un mensaje propio indefinido queda **reabierta**
por esta solicitud, no sustituida en código. Los antiguos ya publicados requieren
revisión/limpieza autorizada, no borrado indiscriminado de la tarjeta.

### Requisitos y límites

- Para Wallet: cuenta emisora, API habilitada, cuenta de servicio autorizada, clase
  aprobada, pase guardado y avisos habilitados en el teléfono. La configuración
  privada existente no demuestra por sí misma autorización ni recepción.
- No hace falta integrar un SDK FCM propio ni registrar tokens de dispositivo para
  usar estos métodos Wallet; Google entrega sus avisos. Mantener has_users como
  criterio local, sin casilla extra de consentimiento Wallet ni filtro wallet_state.
- La guía cita tres mensajes con aviso/24 h y tres actualizaciones con aviso/24 h,
  además de posible throttling. No confirma aquí si son bolsas independientes:
  registrar ambos tipos y respetar los errores del proveedor. Un presupuesto
  compartido adicional sería política local explícita, no un límite API demostrado.
- Aceptación HTTP no prueba entrega, lectura ni permisos del dispositivo.
- La guía mezcla un ejemplo de vuelos/eventos y una condición de tres horas: no
  convertirla en un requisito nuevo de una tarjeta Loyalty sin comprobación específica.
- El esquema confirma NOTIFY_ON_UPDATE; no asumir que cualquier enum mencionado
  en prosa, como DO_NOT_NOTIFY, se acepta: omitir notifyPreference para silencio.
- Caducidad/limpieza son jobs durables, con ámbito por tenant, GET antes del PATCH de
  arrays y conservación de ajenos. No borrar evidencia de un envío incierto antes
  de reconciliarlo; tras expirar, registrar límites de comprobación y nunca reenviar
  automáticamente porque el mensaje ya no aparezca.
- Web Push necesitaría HTTPS, service worker con handler push, permisos del navegador,
  suscripción y claves VAPID privadas, revocación, limpieza de endpoints caducados y
  pruebas por navegador/dispositivo. Es un canal separado y puede requerir instalación
  de la PWA en ciertas plataformas. No lo concede haber guardado un pase Wallet.

## 6. Sellos gráficos específicamente en Wallet

No se encuentra una colección nativa de sellos marcables/progreso gráfico en
LoyaltyObject. Campos de puntos son saldos, no botones o una cuadrícula configurable.
Sí es viable una **imagen de progreso regenerada** en `object.heroImage`, que
sobrescribe la hero de clase para ese objeto, y se actualiza con el mismo pase.

Propuesta: rejilla de iconos personalizados obtenidos/pendientes, con contorno/check
además de color; Pillow genera PNG y el worker actualiza su URL. Mantener contadores
nativos y contentDescription para interpretación/accesibilidad. No incrustar datos
personales, QR o nombre en ese arte ni exponerlos en la URL pública.

Arte inmutable/versionado por diseño, meta y balance (se puede compartir entre
clientes con el mismo progreso). Generar antes del PATCH y servir por HTTPS sin
sesión; evitar URLs iguales con bytes cambiantes y no prometer refresco instantáneo.

Debe elegirse entre hero promocional y hero de sellos: ocupan la misma región.
Alternativa `imageModulesData` conserva el banner comercial, pero la imagen puede
aparecer en detalles y no satisface igual la prioridad de verla al abrir el pase.
No sirve incrustar HTML, CSS, JavaScript ni presentar el PNG de la web como si ya
estuviera instalado en Wallet.

Hallazgo adicional: código/editor recortan hero a **1032×336**; la guía consultada
actualmente recomienda **1032×812**, aproximadamente 5:4. Ajustar preview/recorte a
la referencia vigente, conservando archivos originales. Es una recomendación de
renderizado, no un nuevo límite duro de API. Para metas altas, valorar una barra
gráfica o rejilla legible en vez de reducir excesivamente treinta iconos.

## 7. Email opcional y gestión de clientes

### Registro

Nombre y teléfono obligatorios; correo opcional, sin verificación bloqueante ni
nuevo paso obligatorio. Persistir vacío como NULL, validar solo si se introduce,
normalizar prudentemente y permitir quitarlo desde el perfil.

Propósito inicial: dato de contacto opcional de la tarjeta, visible solo para el
titular y gestores autorizados. No copiarlo a Wallet, QR, JWT ni imágenes; no usarlo
automáticamente para recuperación o marketing y no añadir proveedor de correo.
Capturarlo no prueba propiedad del buzón. Añadirlo en inscripción y perfil, y al
procedimiento de eliminación/retención existente.

### Clientes

Vista predeterminada: búsqueda y filas/fichas con nombre, progreso y estado de premio.
Teléfono/email completos en ficha, no como columnas obligatorias repetidas. Filtros
en panel compacto; selección masiva y redacción solo al activar «Seleccionar».
Mantener comparadores, todas las páginas/exclusiones y revisión firmada.

Ficha del cliente: progreso actual, datos editables, premios pendientes e historial,
con la acción principal de registrar visita/canjear. Móvil en página/panel de detalle;
escritorio lista-detalle. Eliminar/reiniciar dentro de acciones secundarias, con nombre
de acción y confirmación; no iconos ambiguos que ejecuten algo irreversible.

Edición por negocio con authorize_operator, CSRF, tenant, auditoría y control de
versión. Para teléfono, conservar validación, unicidad por local y un procedimiento
seguro de corrección; no desactivar la recuperación actual ni conceder acceso solo
por saber el número/email. Cambiar datos no cambia el ID de cliente ni su pase.

Con promociones coexistentes, el filtro de faltantes usa meta del ciclo del cliente,
no el único goal global actual. Contextualizar por promoción y actualizar snapshots
de selección para no enviar una selección calculada con reglas que ya cambiaron.

## 8. Coherencia visual

Tomar Dashboard como lenguaje visual: superficies claras, verde profundo, acento
medido, espaciado equilibrado, tipografía y estados compartidos. No repetir su
gráfico ni indicadores en todas las páginas. Cada destino conserva una tarea.

Mantener navegación inferior, perfil desde el logo e iconos móviles con nombres
accesibles. Los textos se reservan para datos, decisiones y errores, no eslóganes.
Etiquetas visibles cuando un icono no explica la consecuencia. No añadir pantallas
de resumen redundantes ni tarjetas vacías para rellenar espacio.

## 9. Implementación propuesta y validación

1. Aprobar políticas económicas y modalidad realista de notificación.
2. Versionar promociones/ciclos/premios, con migración aislada y respaldo. Preservar
   columnas y ledger históricos; no reconstruir premios anteriores inventando fechas
   o condiciones: program_versions carece de vínculo temporal fiable con cada canje.
   Señalar excepciones que necesiten revisión comercial.
3. Aplicar transiciones/reinicios y calendario con revisión de impacto, concurrencia,
   límites diarios, timezone y jobs idempotentes. Integrar el mapper por ciclo.
4. Editor compacto/contenido mínimo y ficha de cliente/email opcional. Extender el
   contrato único, no implementar un preview diferente al adaptador real.
5. Sellos gráficos en objetos de desarrollo autorizados y notificaciones según la
   opción aceptada. Limpieza de contenido antiguo solo con alcance revisado.

Criterios: mismo ID/QR/pase antes/después; no pérdida de progreso sin reinicio
confirmado; premios ganados estables; traslados y excedentes trazables; sello/canje
concurrentes y cambios de mes/DST; reinicio del worker sin doble transición; fallo
Google no revierte ledger; separación de tenants; filtros con metas distintas;
email vacío/no válido/edición/borrado; screenshots a 320–1440 px, teclado y lector;
Android real para imagen, textos, permisos de aviso y resultados inciertos.

### Decisiones del propietario antes de construir

- Transición predeterminada: se recomienda respetar el ciclo iniciado; traslado
  para campañas con corte obligatorio, solo tras revisar impacto.
- Fin de acumulación frente a plazo de canje y gracia de promociones cerradas.
- Arrastre de excedentes y convivencia de varios premios pendientes.
- Push: avisos nativos sin mensaje, mensaje temporal aceptado, o Web Push aparte.
- En el frente del pase: hero comercial o progreso gráfico.

No se ha aprobado ninguna respuesta por inferencia. Este documento no autoriza
reinicios, limpieza masiva, cambios de saldos ni nuevas integraciones.

## 10. Cierre del alcance inicial

Implementado sobre la misma aplicación y sin cambiar membresía, credenciales, IDs,
QR ni aislamiento por local:

- Esquema v6 con condiciones inmutables, progreso por ciclo, `earned_rewards`,
  archivo/auditoría, correo opcional, promociones y tablas de Web Push. La migración
  conserva movimientos y jobs, no adopta históricos y marca los snapshots antiguos
  como `legacy_snapshot`, sin atribuirles certeza que los datos no permiten reconstruir.
- Publicación con política `finish` por defecto; `carry` y `reset` requieren impacto,
  operador, motivo, fingerprint vigente e idempotencia. Los premios ganados conservan
  sus términos y se pueden entregar por ciclo exacto aunque exista otro ciclo en curso.
- Promociones temporales/mensuales, finalización y restauración; las automáticas solo
  usan `finish` y cada ocurrencia mensual captura su base vigente. Reinicio individual
  y masivo revisado e idempotente. El calendario usa el servicio/worker existente.
- Editor compacto con pestañas progresivas, muestras de color, campos propios
  dinámicos y contenido esencial por defecto. Ficha de cliente y correo opcional;
  no se añadió proveedor de correo.
- `heroImage` individual con sellos gráficos generados (1032×812) y URL por
  condiciones/saldo, sin PII. Requiere un origen HTTPS realmente accesible; comparte
  región con el hero promocional y no sustituye los contadores nativos.
- Web Push PWA opcional, VAPID privado, endpoints confiables, campañas revisadas,
  entregas persistentes y caducidad. Es independiente de Wallet y de `hasUsers`.
  Los mensajes `TEXT_AND_NOTIFY` de Wallet conservan su comportamiento documentado.

Validación local: **249 pruebas correctas, 1 integración real excluida**; comprobación
Chromium de 42 vistas y de las interacciones del editor, sin desbordes, imágenes rotas
ni excepciones JavaScript. Solo se usaron fixtures y transporte simulado. No se migró
la base operativa, no se hicieron operaciones Wallet/push reales y `RL.png` permanece
byte a byte idéntico.

Siguen pendientes la disponibilidad HTTPS pública, la configuración autorizada de
producción y la comprobación en dispositivos reales del arte Wallet y la recepción
push. Aceptación por Google/navegador no equivale a visualización o recepción.

## Fuentes consultadas

Fecha: 8/12/2026. REST Discovery revisión 20261208; documentación técnica no equivale
a comprobación de recepción o renderizado en dispositivo.

- [Actualizaciones Loyalty](https://developers.google.com/wallet/retail/loyalty-cards/use-cases/updates).
- [Notificaciones Loyalty](https://developers.google.com/wallet/retail/loyalty-cards/use-cases/trigger-push-notifications).
- [Message / displayInterval](https://developers.google.com/wallet/reference/rest/v1/Message).
- [REST Discovery](https://walletobjects.googleapis.com/$discovery/rest?version=v1).
- [Marca e imágenes](https://developers.google.com/wallet/retail/loyalty-cards/resources/brand-guidelines).
- [Loyalty Pass Builder](https://developers.google.com/wallet/retail/loyalty-cards/resources/pass-builder).
- [Alta de emisor](https://developers.google.com/wallet/retail/loyalty-cards/getting-started/issuer-onboarding).
- [Push API de la web](https://developer.mozilla.org/en-US/docs/Web/API/Push_API).
- Referencias del repositorio: `documentacion/Google-Wallet.md` y `Diseno-Web.md`.
