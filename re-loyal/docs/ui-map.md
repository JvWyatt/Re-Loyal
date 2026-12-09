# Mapa de pantallas y decisiones de UI — gestión cotidiana

| Perfil / pantalla | Operación principal | Detalles secundarios y adaptación |
|---|---|---|
| Acceso `/login` | Iniciar sesión negocio/admin | Sin landing extensa; contraseña independiente por local |
| Admin `/admin/` | Gestionar local | Edición de cuenta en desplegable; nombre/logo/estado visibles |
| Contexto admin `/business/*` | Mismas operaciones que negocio | Aviso persistente del local y vuelta al panel; rol real no cambia. Token ligado al local impide escrituras desde pestañas antiguas |
| Resumen `/business/` | Dar sellos | Solo métricas esenciales y últimos clientes; totales incluyen ciclos anteriores |
| Clientes `/business/customers` | Buscar/filtrar/abrir ficha | Tabla en escritorio, fichas sin scroll lateral en móvil; reinicios y borrado requieren revisión |
| Ficha `/business/customers/<id>` | Gestionar cliente | Datos/correo opcional, progreso, premios, historial y auditoría; reinicio individual con versión y motivo |
| Mensajes, dentro de Clientes | Seleccionar → redactar → revisar/confirmar | Redactor aparece al seleccionar; no se envía en DEMO ni se promete entrega |
| Avisos PWA `/business/push` | Redactar → revisar → confirmar | Solo suscripciones PWA activas, canal separado de Wallet y de `hasUsers` |
| Promociones `/business/promotions` | Programar/finalizar | Temporal o mensual; impacto y política de transición explícitos |
| Dar sellos `/business/scan` | Cámara, foto o código → identificar → confirmar sello | Lector local alternativo; detener cámara; pruebas y Wallet en detalles. No hay escaneo que sume automáticamente |
| Cliente identificado | Dar sello / entregar recompensa / nuevo ciclo | Solo acción válida según estado. Se conserva historial y aparece el ciclo |
| Eliminar `/business/customers/<id>/delete` | Confirmar borrado | Cancelar visible, checkbox obligatorio, consecuencias y baja externa explicadas |
| Tu tarjeta `/business/program` | Edición directa → guardar/publicar | La tarjeta es el editor, con herramientas laterales y pestaña inferior Detalles. Campos propios de texto/fecha/cantidad; esenciales por defecto. Regiones reales de Wallet, sin lienzo libre |
| Compartir `/business/qr` | Abrir/copiar URL o descargar QR | La misma URL sirve en NFC. IP LAN explícita, no localhost en teléfono |
| Ajustes `/business/settings` | Reintentar pendientes | Estado de Google, bajas, Apple no conectado y WhatsApp futuro separados |
| Programa público `/p/<slug>` | Alta | Nombre y teléfono obligatorios, correo opcional y consentimiento; duplicado con recuperación visible |
| Recuperación `/recover` | Teléfono + código privado | No SMS simulado ni acceso por número solo |
| Tarjeta `/card` | Mostrar QR / agregar Wallet / descargar | Diseño limpio y QR único, no duplicado en dos paneles; estado extra plegado |
| Mis datos `/profile` | Editar datos y preferencias | Correo opcional; cambio de teléfono protegido; Wallet usa pase guardado. Web Push opt-in solo en producción |
| Descarga `/card.png` | Guardar representación física/digital | Logo superior, información mínima y QR inferior; instantánea no actualizable |

## Principios aplicados

- Hamburguesa sin marco/fondo; área táctil 44×44, foco visible de teclado. Menú modal nativo cerrado por defecto, Escape y retorno al activador; no reserva columna.
- Acciones frecuentes fuera de desplegables; detalles de conexión, pruebas y configuración futura no compiten con dar un sello.
- Un solo botón publica los cambios del formulario, evitando la ambigüedad borrador/publicado que mantuvo el color verde.
- Borrado explícito, sin enlaces GET destructivos. No se oculta el fallo de una baja externa ni se bloquea el teléfono por un fallo Google.
- Sesión SameSite=Lax para volver por enlaces QR/Wallet sin perder innecesariamente el acceso; los POST mantienen validación CSRF, y los del administrador están ligados al local seleccionado.
- En móvil, tablas convertidas en fichas y acciones con altura táctil. Logos del local y RE-LOYAL no se sustituyen entre sí.
- No Apple, avisos push recibidos, OTP o cámara física «simulados como funcionando». Se distingue implementación, prueba por API y prueba pendiente en dispositivo.

Referencias aplicadas: [NN/g progressive disclosure](https://www.nngroup.com/articles/progressive-disclosure/), [W3C modal dialog](https://www.w3.org/WAI/ARIA/apg/patterns/dialog-modal/) y [WCAG 2.2 target size](https://www.w3.org/WAI/WCAG22/Understanding/target-size-minimum.html). El área 44 px elegida supera el mínimo AA y favorece el uso habitual con una mano.

## Navegación adaptativa (v7)

Barra inferior en teléfono/tableta y lateral colapsable en escritorio, distinta por rol:
[mapa, componentes y verificación](adaptive-ui.md). Nuevas pantallas: Actividad
`/business/activity` y `/admin/activity`, Equipo `/business/team` y Premios del cliente
`/p/<slug>/rewards`.
