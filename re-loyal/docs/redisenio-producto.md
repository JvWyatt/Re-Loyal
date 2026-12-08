# Rediseño de producto y consolidación Wallet/PWA

> **Etapa histórica v5.** La ampliación vigente v6 —promociones, condiciones y
> recompensas protegidas, gestión de clientes/email opcional, sellos gráficos en
> Wallet y Web Push— se documenta en los README y en el [cierre de la propuesta de
> evolución](propuestas/2026-12-08-programas-editor-notificaciones.md#10-cierre-del-alcance-inicial).
> Donde este informe difiera, prevalecen esas referencias actuales.

## Entregado

1. AppShell Mobile First con barra inferior por iconos y navegación lateral adaptativa;
   perfil accesible únicamente desde el logo del negocio. Inicio es un pulso agregado
   de avance/recompensas, sin duplicar la lista de clientes ni el programa.
   Administración, clientes, escáner, QR y perfil comparten componentes/tokens.
2. Editor por secciones, logo por archivo/arrastre, hero e imagen de recompensa
   opcionales, fondo, dos órdenes de filas y detalles. No se escriben URLs ni JSON.
   Vista previa en vivo desde el mismo mapper REST, sin guardar ni enviar a Google.
3. Sellos restantes y premios disponibles en campos nativos. El ledger, metas,
   canjes, ciclos, IDs, QR, recuperación y reglas diarias no se transforman.
4. Imágenes re-encodeadas/versionadas por ID y comprobadas por tenant. `/media`
   funciona sin sesión para Google; el origen público HTTPS compone la URL de forma
   automática. El hero usa recorte central, mostrado en la vista previa antes de
   publicar. Archivos y revisiones anteriores no se borran.
5. Mensaje silencioso o con solicitud de aviso; actualizaciones normales silenciosas.
   Un solo mensaje propio vigente, limpieza por IDs conocidos, conservación de los
   ajenos y de auditoría local. Historial completo paginado en `/business/messages`.
6. Manifest, iconos, instalación según navegador, modo standalone, estado offline y
   aviso de nueva versión. Sin operaciones offline ni caché de datos privados. El
   service worker se registra solo en producción y se retira en desarrollo.

## Respaldo y ejecución

Baseline protegido: f10846a y respaldo privado `instance/backups/pre-visual-…/`.
No se inicia/detiene el servidor habitual del usuario. Las verificaciones visuales
usan exclusivamente una DB ficticia y un servidor temporal aislado; no son una
segunda versión del producto. No se utiliza una credencial real para enviar.

La migración v5 solo añade message_type, con TEXT_AND_NOTIFY para filas anteriores.
El agente no ejecuta migraciones contra la DB operativa: los ensayos usan copias.
Al cierre, una consulta de solo lectura observa la DB activa ya en v5 y con
quick_check correcto, frente a v3 al inicio. No se atribuye ese cambio sin evidencia
ni se revierte. `python app.py` aplica únicamente migraciones que sigan pendientes,
con copia previa y bajo los locks oficiales.

```bash
cd re-loyal
source .venv/bin/activate
python app.py --check-config
python app.py
```

No uses flask run ni otro directorio. El build en footer, CSS/JS y /healthz cambia
con estas fuentes. Si ves el menú antiguo, detén la versión previa desde su
terminal y vuelve a ejecutar el comando; no basta con refrescar una web que sigue
sirviendo plantillas del proceso anterior.

## Comprobar personalmente

- Inicio: anillo de avance medio y distribución de tarjetas próximas a recompensa,
  listas para canjear y con ciclo cerrado. Son agregados de las tarjetas actuales,
  no una tendencia inventada ni un total histórico de canjes. Sin tarjetas activas,
  no se presenta un porcentaje engañoso.
- Móvil: iconos Inicio/Clientes/Sellos/Programa/Compartir abajo, con nombres accesibles.
  Escritorio: los mismos destinos con etiquetas. El avatar del negocio abre su perfil.
- Programa: sube una imagen, cambia color y orden; la vista previa debe reflejar
  los cambios. Guarda borrador sin afectar pases; publicar sí solicita actualización.
- Con recursos autorizados de desarrollo, comprueba en Wallet el mismo QR/ID,
  restantes y premios antes/después de sello, canje y siguiente ciclo.
- Clientes: selecciona pases guardados, revisa mensaje y elige con/sin aviso. El
  historial permanece aunque el pase conserve solo el último mensaje propio.
- Compartir: QR, enlace y NFC. Perfil → Conexión e instalación: estado Wallet y PWA. En HTTPS, instala
  desde el navegador cuando lo permita. Offline no registra ni reintenta movimientos.

## Validación

- Pruebas de contrato específicas de producto: **14 correctas**, incluidas
  colisiones de ID con contenido ajeno y origen HTTPS de assets.
- Recorridos afectados de Wallet, migraciones, campañas y supervisión: **100 correctas**.
- Chromium headless sobre datos ficticios: **42 vistas**, a 320/375/390/600/768/1024/
  1440 CSS px, sin desbordamiento horizontal, sin imágenes rotas ni excepciones JS.
  Incluye Inicio, Clientes, Programa, Sellos, Más y Compartir. Vista previa viva
  comprobada al cambiar el nombre sin guardar. No equivale a prueba en Android/iOS.
- Regresión completa tras el ajuste de densidad: **237 correctas, 1 integración real
  excluida**, 156,12 s (232 antes del ajuste).
- Comprobación posterior de producto/runtime/config/CLI: **46 correctas**, 13,34 s.
- Sintaxis JavaScript (`node --check`) y `git diff --check`: correctas.
- Migración privada v3→v5 sobre copia del respaldo: todas las columnas históricas
  conservan exactamente sus valores, FKs válidas y cero trabajos adoptados. La
  copia temporal se elimina; el respaldo privado original permanece.
- `.env`, credencial JSON y PNG canónico conservan los hashes originales. La DB
  operativa se consulta solo para versión/quick_check, sin modificarla ni restaurarla.

Capturas de esta validación usan nombres y datos ficticios; no clientes operativos.

- [Inicio en escritorio](screenshots/inicio-escritorio.png).
- [Inicio en móvil](screenshots/inicio-movil.png).
- [Editor y vista previa Wallet](screenshots/editor-wallet.png).

## Límites honestos

No se ha desplegado un origen HTTPS nuevo ni se ha abierto un túnel. La carga y el
servido de archivos están implementados; Google no puede descargar localhost.
Hasta conectar un dominio accesible, las imágenes locales se ven aquí pero no se
promete su disponibilidad remota. No hay cambio secreto de `.env` para simularlo.

La vista previa comparte datos/plantilla; no reproduce píxel a píxel el renderizador
de Google. Apariencia real, recepción push, políticas del emisor y comportamiento
de instalación iOS/Android requieren validación en dispositivo y recursos
autorizados. No se consumieron cuotas ni se enviaron campañas reales.

Sin Apple, nuevos proveedores, email de cliente, retención destructiva de archivos
históricos ni despliegue comercial automático. Se conserva el adaptador histórico
probado hasta trasladar su cobertura; no constituye otra app expuesta.

## Ajuste de densidad solicitado el 8/12

Sin cambiar saldos, permisos, migraciones ni sincronización:

- Cada destino conserva su tarea. Se retiran eslóganes, accesos cruzados repetidos,
  historial duplicado en Clientes y tarjetas vacías de «todo en orden».
- Inicio no muestra nombres, filas de clientes, datos del programa ni otro menú.
- Logo del negocio como único control de perfil, sin icono de usuario adicional ni
  nombre repetido en la cabecera. Email una vez en el perfil.
- Acciones móviles por icono con aria-label/title, foco y áreas de 48 px. Se mantienen
  explícitas las confirmaciones de sello, canje y eliminación por seguridad.
- Ayudas de filtros y de instalación plegadas en su sección; advertencias de fallo,
  dominio pendiente, contexto administrador y estado offline permanecen visibles.
- Capturas renovadas; cinco pruebas nuevas comprueban estas restricciones. Se
  conservan los filtros, la revisión de mensajes y sus garantías de elegibilidad.
  Se retiran también los estilos del antiguo inicio que ya no tiene referencias.

## Archivos principales

- `templates/platform/{base,components,dashboard,editor,preview,customers,message,
  message_history,settings}.html`: estructura y recorridos.
- `static/css/platform.css`, `static/js/platform.js`: tokens, navegación, editor,
  carga, conexión e instalación. `static/offline.html`: fallback sin datos.
- `services/wallet_design.py`: mapper único; `google_wallet.py`, `wallet_sync.py`,
  `wallet_campaigns.py`, `card_art.py`: proyección, imágenes y mensajes.
- `domain/program.py`: validación del contrato, no del saldo.
- `web/business.py`, `web/platform.py`, `web/pwa.py`, `app.py`: composición/rutas.
- `repositories/migrations.py`: v5. `tests/test_product_design.py` y regresiones
  actualizadas: cobertura del nuevo contrato, no eliminación de comprobaciones.
- ADR 0004 y este informe: decisiones, fuentes y límites.
