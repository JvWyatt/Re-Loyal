# Interfaz adaptativa y navegación por rol

Una sola aplicación Flask/Jinja con una sola capa de rutas, servicios, validaciones y
autenticación. Cambian la navegación y la presentación según el espacio y el rol; no hay
páginas duplicadas por dispositivo.

## Puntos de adaptación únicos

| Rango | Navegación | Diálogos |
|---|---|---|
| Teléfono `<640` | Barra inferior fija con área segura | Hoja inferior |
| Tableta `640–1023` | Barra inferior, hojas de hasta 640 px centradas | Hoja inferior |
| Escritorio `≥1024` | Lateral completo y colapsable, cabecera con el local | Panel lateral / en línea |

Un compacto adicional a 420 px ajusta densidades; no cambia la estructura.

## Navegación por rol (`web/navigation.py`, única definición)

| Rol | Barra móvil | «Más» / lateral de escritorio |
|---|---|---|
| Propietario | Inicio · Programas · **Escanear** · Clientes · Más | Actividad, Promociones, Mensajes, Avisos de la app, Compartir, Equipo, Conexión |
| Empleado | Inicio · **Escanear** · Actividad | — (perfil y salida desde la cabecera) |
| Cliente | Mis tarjetas · Premios · Perfil | Instalar (cuando el navegador lo ofrece) |
| Administrador | Negocios · Actividad | — |

Estadísticas, Suscripción y Soporte no existen como módulos, así que «Más» no los lista.
El administrador no tiene «Inicio» aparte: Negocios ya reúne los totales.

**La navegación solo oculta.** Cada ruta valida en el servidor: `role()` por blueprint y,
para el empleado, `STAFF_ENDPOINTS` (inicio, escáner, movimientos, actividad); cualquier otra
ruta de negocio responde 403 con un mensaje legible. Los empleados no ven clientes, programa,
equipo ni ajustes, ni la baja de clientes, el estado de Wallet o las herramientas de prueba
desde el escáner.

## Rol Empleado (esquema v7, aditivo)

`users.access` (`owner`/`staff`, por defecto `owner`) y `users.disabled`. No se reconstruye la
tabla: ninguna cuenta, ID ni referencia cambia y todas las cuentas actuales quedan como
propietarias. La migración hace copia previa (`.pre-v7`) y se verifica con
`foreign_key_check`. **La BD operativa no se ha migrado**; ocurrirá al arrancar la
aplicación con esta versión, con su copia.

El propietario crea empleados, los desactiva (corte inmediato; se conserva el historial),
reactiva o cambia su contraseña desde **Equipo**. Editar el correo/contraseña del propietario
desde administración ya no toca a los empleados. Máximo 20 por local.

## Sistema de diseño

- Tokens semánticos únicos en `:root` (`--surface`, `--surface-2`, `--tint`, `--ink`,
  `--line`, `--outline-strong`, `--danger`, avisos, espacios, radios, tamaños).
- Tema **claro/oscuro/automático**: `prefers-color-scheme` o elección manual en el perfil
  (se guarda solo la preferencia visual). `theme.js` se carga antes del CSS para evitar
  parpadeo. La tarjeta (`--card-bg`/`--card-ink`) y su QR **no** cambian con el tema:
  representan la tarjeta real del negocio.
- Los colores fijos restantes en CSS son los de la tarjeta de ejemplo y sus superficies
  (logo/QR sobre blanco), intencionalmente fuera del tema.
- Componentes compartidos: barra inferior, lateral colapsable (preferencia en
  `localStorage`), hoja inferior (`dialog.sheet`), menú de acciones por fila, panel de
  filtros, selector de vista, estados vacíos, insignias.
- `viewport-fit=cover` y `env(safe-area-inset-*)`; `dvh`; relleno inferior derivado de la
  altura de la barra para no ocultar contenido; objetivos táctiles ≥44 px; ninguna función
  depende de hover (los controles de edición se muestran con puntero táctil).

## Escáner

La cámara es la pantalla: visor con guía, una línea de instrucciones, cámara automática
(salvo permiso denegado), foto del QR y código manual en una hoja inferior. La barra inferior
se oculta mientras la cámara está activa. Al leer un código se detiene la lectura y se pasa a
la ficha con progreso, un botón grande **Dar un sello**, **Entregar** por cada premio
pendiente y **Escanear siguiente**. Las rutas, claves de operación y reglas son las mismas;
nada se registra hasta que el servidor confirma.

## Editor

Sin cambios de modelo. En `<1024` las herramientas (color, sellos gráficos, imagen) viven en
la hoja **Personalizar**, también al tocar la cartilla; Tarjeta/Detalles pasan arriba y el
guardado es una barra compacta. Selector de vista **Google / Web** (la vista web añade el
progreso y el botón de Google Wallet simulados). **Apple Wallet no se muestra**: no hay
integración y se mantiene la regla de no simular canales no conectados.

## PWA

Se mantiene lo auditado: manifest por negocio, iconos, `standalone`, service worker que solo
guarda `offline.html` e iconos (navegaciones red primero, nada privado en caché), aviso sin
conexión y ninguna operación en cola offline. Se añade `viewport-fit=cover`,
`color-scheme` y `mobile-web-app-capable`.

## Verificación (Chromium real, datos ficticios)

- 101 pantallas medidas en 320, 390, 430, 768, 1024 y 1440 px para propietario, empleado,
  administrador y cliente: **0 desbordes horizontales, 0 objetivos táctiles <44 px, 0
  excepciones JS**.
- Interacciones: hoja «Más», hoja de filtros, menú de acciones, código manual, colapso del
  lateral (232→80 px, persiste), tema manual y automático, hoja de herramientas del editor,
  vista web, guardado, 403 legible para el empleado.
- Claro y oscuro en las pantallas clave. Las cámaras reales y el comportamiento táctil real de
  teléfonos (teclado virtual, áreas seguras físicas) **no** se han podido probar en esta
  máquina: queda pendiente en dispositivo.

Capturas: `docs/screenshots/adaptativo-*.png`.
