# Rediseño de producto y consolidación Wallet/PWA

## Entregado

1. AppShell Mobile First con barra inferior y navegación lateral adaptativa; cuenta
   separada. Inicio nuevo con acción de visita, métricas, últimas altas y programa.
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

- Inicio: tarjeta verde «¿Quién vuelve hoy?», métricas y últimas incorporaciones.
- Móvil: Inicio/Clientes/Sellos/Programa/Más abajo. Escritorio: mismos destinos al
  lado. «Mi cuenta» contiene cierre de sesión, no otro menú principal.
- Programa: sube una imagen, cambia color y orden; la vista previa debe reflejar
  los cambios. Guarda borrador sin afectar pases; publicar sí solicita actualización.
- Con recursos autorizados de desarrollo, comprueba en Wallet el mismo QR/ID,
  restantes y premios antes/después de sello, canje y siguiente ciclo.
- Clientes: selecciona pases guardados, revisa mensaje y elige con/sin aviso. El
  historial permanece aunque el pase conserve solo el último mensaje propio.
- Más: acceso al QR, instrucciones de instalación y estado Wallet. En HTTPS, instala
  desde el navegador cuando lo permita. Offline no registra ni reintenta movimientos.

## Validación

- Pruebas de contrato específicas de producto: **14 correctas**, incluidas
  colisiones de ID con contenido ajeno y origen HTTPS de assets.
- Recorridos afectados de Wallet, migraciones, campañas y supervisión: **100 correctas**.
- Chromium headless sobre datos ficticios: **42 vistas**, a 320/375/390/600/768/1024/
  1440 CSS px, sin desbordamiento horizontal, sin imágenes rotas ni excepciones JS.
  Incluye Inicio, Clientes, Programa, Sellos, Más y Compartir. Vista previa viva
  comprobada al cambiar el nombre sin guardar. No equivale a prueba en Android/iOS.
- Regresión completa final: **232 correctas, 1 integración real excluida**, 125,02 s.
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
