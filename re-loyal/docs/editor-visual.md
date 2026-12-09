# Editor visual directo

La pantalla **Programa** usa la propia tarjeta como editor. Ya no hay un formulario
extenso junto a una vista previa separada.

- **Tarjeta:** editar el nombre del negocio y de la tarjeta, tocar el logo para
  reemplazarlo, ajustar la meta en el campo de restantes y elegir un único color de
  fondo. La tarjeta muestra el logotipo, el nombre, el QR, la leyenda del código,
  los sellos restantes y la cartilla. Titular, premios y movimientos no aparecen en
  la cara principal ni son editables.
- **Detalles:** segunda pestaña con tarjetas editables de encabezado y contenido.
  Empieza vacía: cada módulo (Programa, Recompensa, Condiciones, Estado, Restantes)
  se añade desde el control `+` y se puede ocultar de nuevo. Los módulos ocultos
  conservan su texto al guardar; no se borran por no mostrarse.
- **Campos adicionales:** hasta tres, de tipo texto, fecha ISO real o cantidad no
  negativa (hasta nueve enteros y dos decimales). Cada uno tiene título y contenido,
  se puede subir o quitar y conserva su tipo al guardar. Google los recibe como
  módulos de texto; una fecha no activa caducidad ni una cantidad cambia el saldo.
- **Sellos gráficos:** la cartilla usa el logotipo del negocio. Los sellos obtenidos
  se ven en color y los pendientes en escala de grises con baja opacidad. Se activa
  o desactiva desde las herramientas y se puede simular el progreso en el editor.
  La imagen real de cada pase se genera por condiciones y saldo, sin datos
  personales ni una copia distinta por cliente.
- **Imágenes:** archivo o arrastre, PNG/JPEG/WebP de hasta 5 MB; el hero se recorta
  a 1032×812. No se solicitan URLs manuales. El hero comercial y los sellos gráficos
  compiten por la misma región de Wallet, no son fondos libres.
- **Guardado:** explícito como borrador o publicación. Cambiar diseño no reinicia
  tarjetas. Cambiar condiciones económicas mantiene la revisión de impacto vigente.

La distribución sigue las regiones y los dos órdenes reales admitidos por el mapper
Wallet, no un lienzo de arrastre libre. Google puede ajustar el encuadre y la
disposición final; el editor no es una reproducción píxel a píxel del dispositivo.
Las etiquetas de sistema no son textos personalizados.

Con JavaScript, los cambios de texto, color y orden son inmediatos y no reemplazan
el DOM por HTML recibido del servidor. Las imágenes se suben como recursos
validados, sin publicar. Sin JavaScript quedan visibles los campos existentes de
ambas regiones y se conserva el guardado; añadir/quitar módulos y subir imágenes
requiere JavaScript. Pestañas con teclado, nombres accesibles, foco visible y
revelación de la región de cualquier campo inválido.

## Validación local

- **325 pruebas correctas y 1 integración real excluida**, además de comprobación
  de dependencias, compilación Python y sintaxis JavaScript.
- Pruebas de servidor para tipos, persistencia, conservación de detalles ocultos y
  compatibilidad de campos antiguos.
- Pruebas de la cartilla: dos clientes mantienen objetos e imágenes distintas,
  actualizar uno no modifica el otro y desactivar el gráfico elimina solo el
  `heroImage` de sellos sin tocar QR ni saldo.
- Chromium sobre datos ficticios: edición directa, color, añadir/quitar módulos,
  campos tipados, guardado, filtros sin recarga por texto y selección masiva segura.
- Sin desbordamiento a 320, 390, 768 y 1440 px, ni excepciones JavaScript.
- No se migró la base operativa ni se publicaron recursos reales de Wallet.

Evidencia con datos ficticios: [Tarjeta en escritorio](screenshots/editor-visual-tarjeta.png),
[Detalles en escritorio](screenshots/editor-visual-detalles.png) y
[Detalles en móvil](screenshots/editor-visual-movil.png).

## Correcciones de integridad asociadas

Los términos del ciclo se aplican a Wallet, tarjeta web y PNG; los premios de ciclos
anteriores se pueden entregar por ciclo exacto sin alterar el ciclo actual.
Promociones automáticas usan solo `finish`, capturan la base de cada ocurrencia y
cierran una ocurrencia anterior aunque el worker no despertara en su límite.
Revisión de impacto con snapshot único y reinicios masivos idempotentes.

Los mensajes Wallet vencidos no se envían. Web Push aplica backoff a rechazos
temporales explícitos; respuestas perdidas o envíos interrumpidos quedan
`unknown`, sin repetición automática. Un reintento manual de un resultado incierto
puede duplicar el aviso en el dispositivo, y la interfaz lo advierte. Los endpoints
`gone` se desactivan sin romper el historial ni sus claves foráneas.
