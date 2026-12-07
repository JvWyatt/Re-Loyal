# Diseño, campos y bajas: capacidades reales

Documentación oficial revisada el 7/12/2026. Apple **no está integrado**; no se afirma aplicar configuraciones a pases Apple inexistentes.

## Fondo y recursos gráficos

- Google: `LoyaltyClass.hexBackgroundColor` establece explícitamente el fondo `#RRGGBB`. Si falta, Google puede extraer color del hero/logo. El objeto hereda su clase; no tiene un campo independiente de fondo. El texto nativo no dispone de un control equivalente de color: Google determina contraste/plantilla.
- En la DB real de Gol Dorado se encontraron borrador `#BADA49` y publicado `#183E37`. El cambio guardado no estaba publicado. Ahora Guardar y publicar procesa el formulario actual, verifica el color devuelto por Google y actualiza los objetos existentes. No se publicó ese borrador automáticamente durante el desarrollo.
- El editor ya no incluye imágenes de sellos, final, recompensa ni contraste secundario. Los registros/archivos antiguos se conservan para compatibilidad, pero los nuevos PATCH limpian `heroImage` y `imageModulesData`; no queda una banda de sellos cubriendo un fondo distinto. El logo mantiene URL, archivo y arrastre.
- Apple permite `backgroundColor`, `foregroundColor`, `labelColor` según formato. `storeCard` admite icon/logo/strip; otros estilos pueden usar background/thumbnail. Las áreas están fijadas por plantilla, se escalan/recortan y no equivalen a CSS. No se implementaron controles Apple sin un emisor de .pkpass, certificados y actualización HTTPS/APNs.
- Google permite además hero/imágenes de módulo y máscara de logo, pero no se incorporan por tener soporte teórico si recargan este producto. La tarjeta actual deliberadamente usa logo + color + texto + QR.

## Campos

Google exige IDs/clase/estado para LoyaltyObject y nombre del programa/emisor/logo/revisión para LoyaltyClass. El saldo nativo se conserva como `loyaltyPoints.balance.int`, con etiqueta que incluye la meta; QR, identificador y titular permanecen automáticos. No se pueden editar los sellos mediante un campo informativo.

`textModulesData` permite hasta 10 módulos en clase y otros 10 en objeto; la plantilla y el dispositivo deciden disposición, visibilidad frontal/detalles y truncamiento. RE-LOYAL usa menos: descripción/condiciones seleccionables + hasta 3 textos propios en clase; recompensa/estado/restantes seleccionables en el objeto. Los títulos/contenido de textos propios son configurables, el orden se corresponde con las filas; no se promete ubicación arbitraria. Los cambios se aplican por PATCH, no creando otro pase.

Apple usa grupos `headerFields`, `primaryFields`, `secondaryFields`, `auxiliaryFields`, `backFields`, con keys únicas/labels/values y límites dependientes del estilo y texto. Su guía de formato indica en general 3 header, 1 primary, 4 secondary y 4 auxiliary; storeCard con código cuadrado combina como máximo 4 secondary/auxiliary. El formato puede truncar u omitir contenido; no debe ofrecerse un número ilimitado de campos frontales. Una futura implementación deberá comprobar también el formato vigente en iPhone/Watch. RE-LOYAL no ofrece esas posiciones Apple como si ya estuvieran funcionando.

## Cambios y baja

En Google, logo/color/textos comunes cambian en la misma clase, progreso y recompensa en el mismo objeto. No se cambian IDs ni QR por un diseño. Las clases editadas vuelven a `UNDER_REVIEW` y Google decide aprobación/propagación. Los fallos conservan progreso en DB y permiten reintento; no se afirma cambio instantáneo en un teléfono sin comprobarlo allí.

Google no tiene DELETE de LoyaltyObject. Al eliminar un cliente, se eliminan asociaciones locales, se libera el teléfono y se encola una baja mínima. Tras validar identidad del objeto, el API recibe `EXPIRED`, nombre genérico, saldo cero, QR revocado y módulos/mensajes personales vacíos. Un timeout/rechazo queda pendiente; no impide registrarse con un ID nuevo. La cola respeta el lease del programa para no expirar un pase antes de que termine una emisión en curso. Los mensajes en curso deben terminar antes del borrado para evitar una carrera con un envío.

En Apple, actualizar con el mismo passTypeIdentifier/serial reemplaza el pase y se puede marcar `voided=true`; APNs señala que hay una actualización para descargar. No retira forzosamente un pase del dispositivo. No se implementó esta vía porque todavía no existe emisión Apple en el proyecto.

Un archivo PNG descargado no se modifica remotamente. Es una instantánea del saldo, pero su QR apunta a la identidad validada por el servidor: un cliente eliminado ya no puede recibir sellos con ese código. No se usa el saldo dibujado en una imagen para autorizar un canje.

## Fuentes oficiales

- https://developers.google.com/wallet/reference/rest/v1/loyaltyclass
- https://developers.google.com/wallet/reference/rest/v1/loyaltyobject
- https://developers.google.com/wallet/retail/loyalty-cards/use-cases/updates
- https://developer.apple.com/documentation/walletpasses/pass
- https://developer.apple.com/library/archive/documentation/UserExperience/Conceptual/PassKit_PG/Creating.html
- https://developer.apple.com/library/archive/documentation/UserExperience/Conceptual/PassKit_PG/Updating.html

Mensajería: [investigación previa](wallet-capabilities.md). Las secciones anteriores sobre imágenes describen capacidades teóricas/históricas, no controles que sigan en el editor simplificado.
