# Consolidación — resultados de etapas 0–2

## Etapa 0 — completada

- Baseline anterior protegido en commit local `b6de9ac`, sin push.
- Backup privado: `instance/backups/pre-consolidation-20261207T225318Z/`; fuente,
  bundle Git, configuración y credencial, imágenes y backups SQLite consistentes.
- No se inició/detuvo el servidor del usuario (puerto 5000) ni se modificó su DB.
- Se registró la dirección aprobada en ADR 0001.
- Se consolidó la referencia gráfica en el PNG existente y se fijó su SHA-256,
  sin reconstruir el original raíz ausente ni modificar el recurso servido.
- Pruebas: **189 correctas, 1 integración real excluida** (100,42 s).

Solo se implementan etapas 0–2; editor unificado, imágenes publicadas, representación
nativa del saldo, retención de mensajes, rediseño Mobile First y PWA esperan la
validación del propietario. No se añaden Apple ni proveedores de mensajería.

## Etapa 1 — completada: ejecución y entornos

- Development utiliza Google REAL con configuración local validada; APP_ENV test
  conserva fixtures explícitas, no una segunda aplicación del producto.
- El `.env` existente no se sobrescribe. El modo legado se identifica en consola.
- Clave de sesión privada persistente en desarrollo; producción exige clave explícita.
- Hash de build en consola, cabecera HTTP, /healthz, footer y URLs CSS/JS.
- Lock por base y comprobación de puerto, sin detener procesos ajenos.
- Diagnóstico --check-config sin red ni DB y --check-wallet remoto solo si se solicita.
- Primera regresión completa: **197 correctas, 1 integración excluida** (97,98 s).
- Verificación adicional runtime/config/CLI: **32 correctas** (0,98 s).
- Commit local `ebf1424`, sin push. Etapa 0 registrada en `037a79f`.
- No se han iniciado servicios en los puertos del usuario ni modificado su DB.

## Etapa 2 — completada: persistencia y procesamiento durable

### Qué cambia y qué problema resuelve

- Esquema v4, migraciones separadas del constructor operativo y ensayadas desde
  v1/v2/v3. DDL y user_version atómicos por versión; rollback ante interrupción.
  Backup API consistente antes de cada cambio, verificado y privado; nunca se
  sobrescribe una copia anterior. No se migró la DB operativa durante el trabajo.
- WAL y unidades de lectura query-only separadas de escrituras BEGIN IMMEDIATE:
  consultar pantallas ya no adquiere innecesariamente el lock escritor.
- Outbox wallet_jobs y worker_heartbeats. Publicar, inscribir, mover sellos/canjear,
  comenzar ciclo, editar perfil, eliminar y confirmar mensajes registra trabajo
  junto al cambio local: no se pierde el enqueue entre commit y un hilo efímero.
- Dispatcher único reutiliza WalletSync y WalletCampaigns, con adaptadores
  inyectables para tests. Las rutas normales no hacen llamadas Google; la firma
  del enlace es local. Se retira el hilo daemon por campaña, no el adaptador probado.
- Claim atómico, clave única, propietario y fencing al finalizar. Lease de job
  de 15 minutos, backoff 60 s–1 h, máximo de ocho fallos de procesamiento. Jobs
  atrasados proyectan el estado vigente. Los movimientos no se revierten por
  fallos del proveedor. Las bajas del worker se dirigen a un ID concreto.
- Envíos interrumpidos en sending/unknown se consultan por GET, nunca se repite
  automáticamente el POST. Si no aparecen confirmados, quedan inciertos para
  revisión. No se promete exactly-once remoto ni recepción push.
- No hay adopción histórica en migración/arranque. --sync-wallet registra hasta
  25 pendientes explícitamente y no llama a Google; el próximo worker sí los
  procesa. Los jobs nuevos ya registrados se recuperan tras reiniciar.
- Un único comando foreground inicia web y un hijo no daemon. Handshake, locks
  por DB/rol, heartbeat y supervisión: la muerte del worker detiene la web; la
  pérdida del padre detiene al hijo. Ctrl+C/SIGTERM cierran ambos. Si un trabajo
  bloquea el cierre más de 35 s, se termina solo el hijo propio; queda recuperable
  por lease. Pipes evitan el bloqueo observado al matar un hijo mientras esperaba
  un multiprocessing.Event. La regresión comprueba ese caso.
- Versiones instaladas fijadas en requirements.lock. Se ajusta el rango Pillow a
  <14 para incluir el 13.0.0 que realmente usa y valida este entorno; no se instala
  ni actualiza ningún paquete durante la consolidación. El snapshot no incluye
  hashes de distribuciones ni garantiza otras plataformas/versiones Python.

### Archivos creados, modificados y retirados

Etapa 0:

- Nuevos: `docs/adr/0001-consolidacion-aprobada.md` y este informe.
- Modificados: `tests/test_branding.py`, `static/images/README.md`. El PNG/SVG no
  cambia; el PNG servido queda fijado por SHA-256. El baseline b6de9ac registra
  también trabajo previo que estaba sin versionar y sus retiradas preexistentes,
  no las presenta como funcionalidades nuevas de esta consolidación.

Etapa 1:

- Nuevos: `services/runtime.py`, `tests/test_runtime.py`,
  `docs/adr/0002-entorno-y-ejecucion.md`.
- Modificados: `app.py`, `config.py`, `.env.example`, `web/platform.py`,
  `templates/platform/base.html`, `tests/test_config.py` y este informe.

Etapa 2 (rutas relativas a re-loyal/, salvo indicación):

- Nuevos: `repositories/schema.py`, `repositories/migrations.py`,
  `repositories/jobs.py`, `services/wallet_worker.py`, `requirements.lock`,
  `tests/test_durable.py`, `tests/test_supervision.py`,
  `docs/adr/0003-persistencia-y-trabajos-durables.md`.
- Modificados: `repositories/platform.py`, `services/platform_service.py`,
  `services/wallet_sync.py`, `services/wallet_campaigns.py`, `services/runtime.py`,
  `app.py`, `web/platform.py`, `web/business.py`, `web/customer.py`,
  `tests/test_refinements.py`, `tests/test_daily_operations.py`, `requirements.txt`,
  `README.md`, `docs/architecture.md`, este informe, y `.gitignore`/`README.md`
  de la raíz.
- Retirado: despacho efímero por Thread daemon y migración desde las fábricas
  operativas. No se elimina ningún archivo histórico ni dato del usuario; el
  esquema se extrae a un módulo, conservando imports de fixtures compatibles.

### Pruebas y evidencia de aceptación

Entorno: Linux, Python 3.14.4; DB temporales y transporte Google de contrato.

```bash
PYTHONDONTWRITEBYTECODE=1 TMPDIR=/tmp/opencode .venv/bin/python -B -m pytest -q -p no:cacheprovider -m 'not integration'
.venv/bin/python -m pip check
.venv/bin/python -m pip install --dry-run --no-index -r requirements.lock
git diff --check
```

- Regresión final: **217 correctas, 1 integración real excluida**, 112,52 s.
- Nuevas pruebas de durabilidad/supervisión: **17 correctas**, 15,08 s.
- Compatibilidad de cuentas, permisos, tenants, QR/IDs, saldo/ledger, ciclos,
  selección, segmentación, mensajes e idempotencia: regresión completa sin fallos.
- v1/v2/v3→v4, backups, rollback DDL/datos/versión, migradores concurrentes,
  rechazo sin modificación de DB ajena/futura y fábricas que no migran.
- Lectura concurrente con escritura y rechazo de escrituras desde read().
- Enqueue+dominio atómicos, deduplicación, claims concurrentes, crash/reclaim y
  rechazo de finalización de un propietario antiguo; backoff acotado.
- Crash después de aceptar un mensaje: recuperación consulta el mismo mensaje,
  **un único addMessage**. Mensaje incierto ausente: ningún POST adicional.
- Borrado cancela jobs; una baja dirigida no procesa otra tarjeta pendiente.
- Arranque CLI en DB vacía/puerto efímero: build y health coherentes, rechazo de
  segunda web/worker, SIGTERM limpio, fallo del hijo y muerte del padre sin worker
  huérfano activo. Nunca se arranca o detiene el servidor habitual del propietario.
- --check-config con configuración existente: correcto, desarrollo/Google REAL,
  sin API remota, sin DB nueva y sin iniciar servicios.
- pip check: correcto. Dry-run offline del lock: todas las dependencias ya
  satisfechas; no se instalan paquetes. git diff --check: correcto.

Comprobación adicional privada (sin mostrar filas ni datos personales): migración
v3→v4 de una copia del snapshot de la DB de plataforma. Huellas de **todas las
tablas históricas idénticas**, foreign_key_check correcto, cero jobs adoptados.
La DB operativa conserva esquema v3, quick_check correcto y ninguna tabla v4.
`.env`, credencial JSON y logo conservan sus hashes. No se llama a Google, no hay
push y no se despliega. El respaldo privado original permanece fuera de Git.

### Limitaciones que permanecen

- La instalación operativa todavía no está migrada: el primer arranque oficial
  hará v3→v4 localmente. Debe hacerlo el propietario con el servidor anterior
  detenido, especialmente si esa versión antigua no tiene locks.
- --check-config comprueba configuración/clave local, no permisos OAuth. No se
  ejecutaron --check-wallet ni la integración real durante estas etapas. Recepción
  push, apariencia en dispositivo y propagación Google continúan sin validación.
- Los históricos sin job no se procesan solos. Jobs failed y resultados uncertain
  requieren revisión/reintento explícito; /healthz expone contadores. El heartbeat
  puede parecer stale durante una llamada larga; no es prueba de entrega externa.
- No se promete apagado instantáneo de una llamada externa ni entrega exactly-once.
  Cierres forzados pueden esperar hasta 15 minutos de lease antes de recuperar.
- Sin hosting nuevo de imágenes, editor/preview fieles unificados, saldo nativo,
  poda del mensaje propio, limpieza/retención de jobs, rediseño UI o PWA todavía.
- Sin despliegue comercial: faltan WSGI/TLS, bootstrap no demo, monitorización,
  pruebas de carga, procedimientos operativos de restauración/retención y pruebas
  en otras plataformas. --worker ofrece el proceso foreground, no un despliegue.

## Comando oficial y comprobación personal

1. Detén tú mismo la versión anterior desde su terminal si sigue ejecutándose.
   No sobrescribas .env ni credenciales y conserva el respaldo privado.
2. Desde la raíz, prepara la terminal y realiza el diagnóstico sin red:

   ```bash
   cd re-loyal
   source .venv/bin/activate
   python app.py --check-config
   ```

3. Inicia **solo**:

   ```bash
   python app.py
   ```

   El CLI migra con copia previa y arranca web+worker. Comprueba build, entorno
   development, Google REAL, DB esperada, ambos PID y URL anunciada. No necesitas
   alternar GOOGLE_WALLET_MODE ni lanzar otro worker.
4. Abre http://127.0.0.1:5000/login y /healthz (o el puerto anunciado). Comprueba
   el mismo build en footer/cabecera/salud, schema=4 y worker=active. Revisa tus
   locales, clientes y balances sin realizar una campaña masiva.
5. Solo con un recurso y cliente autorizados de desarrollo, registra una operación
   y consulta que el job termina y el pase se actualiza; el saldo local no debe
   perderse si Google falla. Probar envío/recepción real requiere tu decisión
   explícita y un dispositivo; aceptación no significa recepción push.
6. Ctrl+C debe cerrar web y worker. Repite el mismo comando para comprobar que
   conserva sesión/DB y recupera jobs registrados. Una segunda copia debe fallar
   sin detener la primera. No uses flask run ni cambies de puerto para ocultar una
   copia antigua.

No ejecutes --sync-wallet como diagnóstico inocuo: adopta históricos que el worker
procesará realmente. No es necesario para arrancar ni para los trabajos nuevos.
