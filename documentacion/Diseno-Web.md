# Diseño web Mobile First — guía de implementación

Propuesta técnica para la plataforma de fidelización. No prescribe un framework ni sustituye una auditoría de la interfaz existente.

## 1. Principios

Una aplicación web, un conjunto de rutas, componentes y reglas de negocio. Adaptar la presentación al espacio disponible, no crear versiones separadas por sistema operativo. Priorizar tareas frecuentes del comercio: identificar cliente, registrar sello, consultar progreso, canjear y administrar programa. El diseño de la aplicación administrativa es independiente del diseño de pases de Wallet.

## 2. Navegación adaptativa

Propuesta inicial: Inicio, Clientes, acción operativa (escanear/registrar), Programa y Más. Validar si la acción operativa debe ser botón contextual en vez de destino. Mantener entre tres y cinco destinos primarios; el resto en navegación secundaria. Perfil mediante avatar; separar cuenta personal, comercio y configuración del programa. Inicio muestra actividad y acciones prioritarias, no un catálogo repetido del menú.

| Ancho orientativo | Presentación |
|---|---|
| Menor de 600 CSS px | Barra inferior, una columna |
| 600–839 CSS px | Rail o barra inferior según contenido |
| Desde 840 CSS px | Rail o lateral, paneles cuando aporten valor |

Son puntos de partida del producto, no requisitos universales. Probar contenido, zoom y orientación. Usar CSS Grid/Flexbox, media/container queries, dimensiones fluidas y max-width. Mantener ruta activa, historial y botón atrás. No ocultar operaciones esenciales por dispositivo.

## 3. Sistema de diseño

Centralizar tokens semánticos de color (surface, on-surface, primary, error, outline), tipografía, espaciado, radios y elevación. Propuesta de escala de espacio: 4, 8, 12, 16, 24, 32 px. Usar un único conjunto de iconos. Diferenciar botones primarios, secundarios y destructivos. Evitar sombras y contenedores innecesarios. Separar marca de plataforma de color configurable de la tarjeta.

Componentes compartidos: AppShell, Navigation, PageHeader, Button, IconButton, TextField, Select, Dialog, BottomSheet, ListItem, DataTable, EmptyState, Skeleton, Toast, ErrorState y CardPreview. Definir estados normal, foco, activo, deshabilitado, carga y error. No duplicar CSS por pantalla. Elegir librería tras inspeccionar stack y dependencias.

## 4. Pantallas y flujos

| Pantalla | Móvil | Pantalla amplia |
|---|---|---|
| Inicio | Resumen y acción principal | Resumen y actividad en columnas |
| Clientes | Lista buscable y detalle | Lista y detalle cuando convenga |
| Sellos/canje | Flujo breve, confirmación | Mismo flujo, panel contextual |
| Editor | Secciones plegables y vista previa accesible | Controles y preview lado a lado |
| Mensajes | Composición, alcance y estado | Composición e historial |
| Perfil | Cuenta, comercio, seguridad | Misma estructura |

Mostrar consecuencias antes de acciones masivas. Evitar navegación duplicada. Conservar borradores cuando sea apropiado. Confirmar canjes y acciones destructivas; prevenir doble envío. Estados vacíos con acción útil. Tablas complejas pueden conservar scroll localizado si no existe representación equivalente; nunca provocar scroll horizontal de toda la página.

## 5. Interacción táctil y accesibilidad

Objetivo de producto: áreas táctiles de 48 CSS px cuando sea viable; WCAG 2.2 AA establece requisitos específicos y excepciones para tamaño de objetivos. Contraste de texto normal al menos 4.5:1, texto grande 3:1, componentes relevantes 3:1 según criterio aplicable. No transmitir estados solo por color. HTML semántico, labels, foco visible, orden lógico, navegación por teclado, mensajes de error asociados y avisos accesibles. Respetar prefers-reduced-motion. Probar lector de pantalla y zoom. No bloquear pinch zoom.

Usar viewport responsive, safe-area-inset para barras fijas y espacio inferior suficiente para contenido. Considerar teclado virtual y unidades dvh con fallback. Evitar hover como único acceso. En diálogos controlar foco y restaurarlo al cerrar; no usar bottom sheet para formularios extensos si una página resulta más clara.

## 6. PWA y actualización

Evaluar manifest con nombre, iconos, start_url, scope y display standalone. Servir por HTTPS en despliegue. La instalación y capacidades varían entre navegadores; ofrecer instrucciones para iOS sin prometer un prompt universal. Service worker opcional según necesidad: versionar cachés, evitar servir bundles antiguos, no cachear indiscriminadamente respuestas autenticadas. En desarrollo deshabilitar o aislar el service worker y documentar cómo limpiar registros previos. No almacenar operaciones de sellos/canje offline sin estrategia de conflictos y seguridad. Mostrar estado de red y actualización disponible.

## 7. Rendimiento y pruebas

Optimizar imágenes, dividir código por rutas cuando aporte valor, evitar dependencias duplicadas, medir LCP/INP/CLS en dispositivos reales. Probar anchos 320, 375, 390, 600, 768, 1024 y 1440 CSS px, orientación horizontal, teclado virtual, zoom, red lenta, Android Chrome e iOS Safari. Probar también escritorio con teclado y mouse. Verificar navegación, permisos, estados de error, foco y que la barra inferior no cubra acciones. Automatizar flujos críticos y capturas de regresión visual.

## 8. Referencias oficiales para consulta

Estas referencias de diseño se incluyen como índice de consulta; no se afirma haber leído exhaustivamente cada página en esta entrega.

- [Material Design 3](https://m3.material.io/)
- [Navigation bar](https://m3.material.io/components/navigation-bar/overview)
- [Navigation rail](https://m3.material.io/components/navigation-rail/overview)
- [Bottom sheets](https://m3.material.io/components/bottom-sheets/overview)
- [Material Symbols](https://fonts.google.com/icons)
- [Responsive design](https://web.dev/learn/design/)
- [PWA](https://web.dev/learn/pwa/)
- [Accesibilidad](https://web.dev/learn/accessibility/)
- [WCAG 2.2](https://www.w3.org/TR/WCAG22/)
- [Apple Human Interface Guidelines](https://developer.apple.com/design/human-interface-guidelines/)
- [MDN CSS](https://developer.mozilla.org/en-US/docs/Web/CSS)

## 9. Criterios de aceptación

Una sola ruta por tarea, componentes compartidos, navegación coherente, ausencia de desbordamiento global, acceso táctil y por teclado, identidad de comercio clara, perfil accesible, editor usable en móvil, ausencia de versiones antiguas servidas por caché. No modificar backend solo por razones estéticas. Documentar excepciones y validar antes de retirar componentes anteriores.
