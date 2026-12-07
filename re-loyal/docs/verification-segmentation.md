# Segmentación y mensajes Wallet

## Criterio vigente: pase guardado, sin permiso adicional RE-LOYAL

Por decisión del producto, el único criterio de disponibilidad del destinatario es **pase guardado (`hasUsers`)**. `wallet_consent` y `wallet_state` no se consultan en elegibilidad. Tampoco se cancelan campañas por esa marca al editar datos del cliente. Se conservan columna/valores históricos sin alterarlos ni afirmar un consentimiento nuevo. Las casillas Wallet se retiraron del alta y del perfil. La sincronización pendiente no bloquea mensajes. El transporte mantiene la dirección del objeto, la identidad, las cuotas de Google y la separación REAL/DEMO; no son criterios adicionales de segmentación.

Nuevo filtro combinable: Google Wallet → Todos / Pase guardado / Guardado no confirmado. Se firma junto con el criterio de sellos, se conserva al paginar y al cambiarlo se limpia la selección. El guardado procede de la última sincronización; al enviar se vuelve a validar por GET. No es un recibo de notificaciones habilitadas ni de recepción. El segmento sin guardado queda visible para WhatsApp futuro, sin implementar ni simular ese canal y sin cambiar su preferencia independiente.

**Validación vigente:** 38 pruebas de mensajes correctas; regresión completa con 184 correctas, 1 integración excluida y el fallo ajeno ya conocido por ausencia de `RL.png` en la raíz. Pruebas de contrato con la antigua marca en 0 y en 1 confirman exactamente un addMessage al mismo pase guardado, sin cambiar esa marca. Editar el perfil y volver a sincronizar no cancela el borrador por ese dato. Se prueban combinaciones Wallet/sellos, filtro inválido, aislamiento, selección firmada y revisión del segmento sin pase (sin envío).

Chromium en DB temporal: 56 pases guardados con `wallet_consent=0` siguen seleccionables y aptos; los filtros de guardado y no confirmado se actualizan automáticamente, preservan paginación y limpian selección. Se mantienen los cuatro comparadores y siete anchos, sin errores JavaScript ni overflow. No se iniciaron/reiniciaron servidores operativos ni se enviaron mensajes reales; el servidor temporal de prueba se cerró al terminar.

Los resultados y referencias a permisos en los apartados históricos siguientes documentan la evolución anterior, no una restricción vigente.

## Funcionamiento actual

- Solo comparaciones de **sellos faltantes**: Igual a (predeterminada), Mayor que, Menor que y Entre inclusivo. Sin categorías ni porcentajes; meta del programa publicado, no del borrador.
- Validación en servidor y navegador de enteros de cero a la meta y rango ordenado. Resultados automáticos, limpieza del filtro y selección reiniciada al cambiar criterios.
- Progreso por tarjeta; activas, pendientes de canje y canjeadas diferenciadas. Las canjeadas no participan en filtros numéricos; siguen visibles sin filtro con su estado.
- Páginas de 25 filas. Las casillas individuales no están deshabilitadas por los requisitos de Wallet: cualquier cliente se puede seleccionar, mostrando cuántos están listos y cuántos requieren completar requisitos. El envío permanece bloqueado si la selección incluye contactos no aptos. Selección múltiple o todos los elegibles de todas las páginas, con exclusiones y sin duplicados. Contadores de total, coincidencias, elegibles y seleccionados.
- Referencia firmada de selección ligada a local, operador, criterio, meta y conjunto elegible; se rechazan manipulación, cambios y caducidad. El servidor no acepta IDs ajenos al filtro/local.
- Revisión idempotente para el mismo formulario. Confirmación idempotente con filas durables, leases y cuotas existentes. El envío completo es automático; se puede reanudar lo pendiente tras reiniciar el servidor. Estados inciertos solo se comprueban por GET, nunca se repostean a ciegas.
- Se conserva `loyaltyObject/addMessage` con `TEXT_AND_NOTIFY`; sin transporte ficticio ni integración Apple inventada. Consulta de estado de solo lectura, aislada por local.

## Pruebas realizadas

Las pruebas automatizadas de envío usan el transporte REST de contrato del proyecto, **no teléfonos ni Google en vivo**. Cubren cuatro comparadores, límites estrictos, extremos inclusivos, enteros/rangos inválidos, meta publicada distinta del borrador, cero pendiente frente a canjeada, cuotas, aislamiento, permisos, consentimiento retirado, mensajes inciertos y confirmaciones concurrentes.

Un recorrido HTTP prepara 56 pases de prueba, selecciona 55 excluyendo uno, revisa dos veces el mismo formulario y confirma dos veces: exactamente 55 llamadas distintas a addMessage, cero para el excluido y ningún duplicado. Verifica las tres páginas, token obsoleto/manipulado y destinatario fuera del filtro. El endpoint de estado informa 55 aceptados por el transporte de contrato.

Chromium con DB temporal DEMO: selección individual/múltiple, persistencia entre páginas, todos los 56, exclusión individual, deselección colectiva, cuatro comparadores, cambio automático de filtro y borrado inmediato de selección. Siete anchos (320–1440 px), sin overflow ni excepciones JavaScript. En ese entorno se prepararon deliberadamente filas elegibles ficticias para probar la UI; **no se alteraron permisos ni clientes reales** y no se envió nada desde DEMO.

Regresión general final: **176 correctas, 1 integración excluida y 1 fallo ajeno a este módulo**, porque falta el archivo original `RL.png` en la raíz que espera `test_branding.py`. No se recreó ni sustituyó ese recurso. Las 30 pruebas del archivo de mensajes pasan. `git diff --check` y la validación sintáctica JavaScript no detectan errores.

## Pendiente externo: recepción real

Corrección posterior de interacción: **33 pruebas de mensajes pasan**. Selección y revisión están separadas del envío: con cualquier contacto seleccionado se permite revisar el mensaje válido, incluso en DEMO o con requisitos pendientes. El servidor muestra texto/nombres reales y todos los motivos pendientes en una vista previa; no crea ni envía una campaña en esos casos. El flujo REAL apto conserva revisión persistida, confirmación e idempotencia existentes.

Chromium comprueba además un contacto sin requisitos: puede marcarse y desmarcarse, persiste al paginar, y puede añadirse a todos los elegibles. Un POST nativo de revisión con 57 seleccionados (56 aptos y uno no apto) muestra el mensaje y los 57 nombres, sin formulario de envío ni llamadas a Google. También se prueba revisión DEMO de un pase apto y se mantiene la protección contra enviar silenciosamente solo al subconjunto apto. No se modifican consentimientos.

El diagnóstico previo de la base operativa encontró DEMO, tres clientes, cero consentimientos Wallet, un guardado confirmado y cero destinatarios elegibles. No se eligieron clientes arbitrarios ni se concedió consentimiento.

Para comprobar recepción hace falta un destinatario de prueba identificado que dé su consentimiento, guarde un pase válido, confirme notificaciones habilitadas y autorice un mensaje concreto en un proceso REAL. Después se verifica la presencia del mensaje por GET y, **por separado**, el destinatario confirma su aparición/notificación en el dispositivo. Google puede aceptar el mensaje sin mostrar push; no hay recibo de entrega/lectura en esta integración. No se realizó ni se afirma esa prueba física en esta etapa.
