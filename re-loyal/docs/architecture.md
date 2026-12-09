# Arquitectura de plataforma

## Estado vigente — producto visual y esquema v6

El [editor visual vigente](editor-visual.md) sustituye el formulario y su preview
separado por controles directos en Tarjeta/Detalles. Conserva el mismo contrato
`validate_program` y mapper de publicación; los campos propios tipados persisten
en el JSON del programa sin otra migración. Fecha/cantidad siguen siendo módulos
informativos de Wallet, no modifican su ledger ni configuran vencimientos.

El [informe de rediseño](redisenio-producto.md) y [ADR 0004](adr/0004-producto-visual-wallet-pwa.md)
amplían las etapas 0–2: AppShell adaptativo, mapper único en services/wallet_design.py,
imágenes cargadas desde dispositivo, saldos nativos y un mensaje propio vigente con
historial completo, además de PWA sin caché de datos privados. v5 añadió el tipo de
mensaje sin transformar movimientos ni generar trabajos históricos. v6 incorpora
condiciones inmutables por ciclo, promociones/transiciones, recompensas ganadas,
archivo y auditoría, correo opcional y Web Push; conserva los datos y jobs anteriores.

Referencia de ejecución: [README raíz](../../README.md). Decisiones: [ADR 0001](adr/0001-consolidacion-aprobada.md), [ADR 0002](adr/0002-entorno-y-ejecucion.md), [ADR 0003](adr/0003-persistencia-y-trabajos-durables.md).

La etapa actual mantiene Flask y los servicios existentes. Admin puede seleccionar un local en su sesión sin cambiar de rol; `g.business_id` delimita las vistas y CSRF ligado al contexto impide escrituras entre pestañas/locales. `authorize_operator` admite al dueño o administrador y registra su ID real.

El borrado local es transaccional y completo; `wallet_revocations` conserva IDs mínimos sin nombre/teléfono para expirar/redactar el objeto externo. Se registra además un job dirigido de baja y se cancelan los jobs de tarjeta/mensaje. Comparte el lease del programa con emisión/sincronización. Los mensajes en curso bloquean temporalmente el borrado. La migración v4 añade wallet_jobs y worker_heartbeats sin convertir históricos en trabajos nuevos.

Los ciclos normales empiezan explícitamente después de entregar la recompensa. El saldo no supera la meta ni se reinicia mientras haya recompensa pendiente. El límite diario también cruza ciclos. Historial, métricas e ID Wallet sobreviven al cambio de ciclo.

El editor no expone controles manuales de sellos ni color de texto nativo Google. Logo/fondo y módulos adicionales se publican desde el mismo formulario y se aplican a clase/objetos existentes. Con HTTPS, `wallet_sync` genera para cada objeto un `heroImage` de progreso a partir de sus condiciones y saldo, sin PII; comparte región con el hero promocional y mantiene campos nativos como alternativa textual. El PNG y la web usan composición mínima. Ver [mapa UI](ui-map.md) y [cierre de evolución](propuestas/2026-12-08-programas-editor-notificaciones.md#10-cierre-del-alcance-inicial); los informes de capacidades/validación anteriores conservan su contexto histórico.

Los informes de refinamiento anteriores describen su momento histórico. Los datos del antiguo permiso Wallet se conservan, pero no autorizan ni bloquean mensajes: el único criterio de destinatario es pase guardado (`has_users`).

`services/wallet_campaigns.py` encapsula segmentación, revisión persistente, confirmación, leases y cuota de mensajes por tarjeta. Envía por LoyaltyObject.addMessage y no por clase. Un resultado incierto no reintenta POST: permite reconciliar por GET. Los PATCH de progreso no incluyen `messages`, por lo que no eliminan campañas anteriores. No hay implementación Apple ni simulación de envíos en DEMO. Véase [capacidades](wallet-capabilities.md).

En uso normal se mantiene un sello al día. `--loyalty-tests` permite cantidades personalizadas y operaciones auditadas de prueba. El siguiente ciclo normal se inicia explícitamente tras canjear, sin necesitar ese flag. Historial y estadísticas sobreviven; el objeto Wallet no se reemplaza.

## Un único recorrido

`app.py` compone Flask y CLI; `web/platform.py` registra autenticación, admin, negocio y consumidor. No registra studio manual ni el piloto viejo. Las URLs canónicas son `/login`, `/admin/`, `/business/...`, `/p/<slug>...`.

```
web/auth.py, admin.py, business.py, customer.py   HTTP y permisos
web/security.py, platform.py                    CSRF, red, cabeceras, roles
domain/program.py                              validación de datos/diseño
services/platform_service.py                    casos de uso y transacciones
repositories/platform.py                        unidades de lectura/escritura
repositories/schema.py, migrations.py           esquemas históricos y migraciones versionadas
repositories/jobs.py                            enqueue, claim y fencing transaccionales
services/google_wallet.py, jwt_service.py        transporte y firma reutilizados
services/wallet_sync.py                         proyección/versiones/leases y bajas dirigidas
services/loyalty_programs.py                    condiciones, promociones, ciclos y derechos ganados
services/wallet_campaigns.py                    mensajes Google segmentados y auditados
services/push.py                                suscripciones/campañas Web Push y VAPID
services/wallet_worker.py                       dispatcher único y proceso supervisado
services/runtime.py                             build, locks, puerto y ciclo foreground
services/card_art.py                            PNG web y banner público sin PII
services/notifications.py                       contrato proveedor/plantillas/cola
templates/platform/, static/{css,js}/platform.*  única interfaz
```

SQLite es suficiente para la prueba local. No se introducen ORM, Redis ni workers distribuidos. WAL, conexiones cortas, lecturas query-only y escrituras BEGIN IMMEDIATE. El servicio ejecuta SQL parametrizado; la lógica de fidelización no vive en vistas ni en Wallet. FKs compuestas relacionan movimiento/evento con tarjeta y negocio. No se confía en business_id de formularios: procede de la cuenta autenticada o URL pública resuelta.

## Publicación

Un programa por negocio: `draft` separado de `published`, contador de revisión y copias inmutables en `program_versions`. v6 separa además las condiciones económicas (`loyalty_terms`), el ciclo actual y los derechos en `earned_rewards`. Un ciclo no vacío conserva sus condiciones por defecto; `carry`/`reset` exigen impacto revisado, fingerprint vigente, operador y motivo. Las promociones automáticas solo usan `finish`. El canje referencia el ciclo exacto del derecho: entregar un premio anterior no altera el ciclo actual. Wallet, web y PNG combinan el diseño vigente con las condiciones del ciclo; las condiciones variables se proyectan en el objeto, no en la clase compartida. Clase Wallet estable del programa y objetos individuales estables por tarjeta; no se adoptan clases antiguas por nombre del negocio.

## Transacción y sincronización

Alta, publicación, movimiento, ciclo, perfil, baja y confirmación insertan jobs junto a sus cambios en la misma transacción. HTTP no llama a Google; el worker supervisado reutiliza los adaptadores existentes después del commit. Un lease por programa serializa sincronizaciones. Si cambian tarjeta/revisión durante una llamada, sigue pendiente y se reintenta. Los jobs proyectan el estado vigente. Un envío incierto solo se reconcilia por GET.

El CLI de desarrollo es el dueño de migración, servidor y worker. Las fábricas operativas no migran. No se adoptan pendientes históricos silenciosamente; la adopción CLI es explícita y acotada. El modo test inyectado permite el mismo dispatcher en línea con transporte de contrato, no una segunda aplicación. [Detalle de recuperación](adr/0003-persistencia-y-trabajos-durables.md).

`wallet_state` y `wallet_version` describen preparación/sincronización; `has_users` únicamente refleja lo que Google informó sobre guardado. No se confunde «clic», «objeto creado» y «agregado a la cuenta».

## Identidad y privacidad

Contraseñas scrypt, sesión firmada HttpOnly/SameSite, CSRF en todos los POST y rate limits persistentes. Clave de sesión privada persistente en desarrollo; producción exige clave explícita. No OTP ficticio: código privado + teléfono para recuperación, código obligatorio al cambiar teléfono. El correo es opcional y no habilita recuperación ni envíos. La preferencia comercial histórica es independiente de Wallet; Web Push requiere suscripción propia y conserva VAPID fuera de Git. QR individual no permite modificaciones. Uploads raster decodificados/re-encodeados, límites y propiedad del tenant. La descarga remota para PNG usa public_image con controles SSRF; no se promete hosting público de las imágenes subidas.

APP_ENV distingue desarrollo, tests y producción. Desarrollo usa Google real sin alternar modos; las fixtures test conservan compatibilidad DEMO/REAL y LAN histórica. El CLI normal rechaza ese LAN DEMO. Recursos subidos usan el origen público HTTPS de la aplicación o assets; ese dominio debe estar realmente desplegado. No se añaden proveedores ni se publica un servidor automáticamente.

## Conservación y limpieza

Base piloto, credenciales, `.env`, gráficos y recursos Google históricos no se eliminan durante consolidación. Las retiradas de vistas/servicios del piloto y studio preceden al baseline protegido b6de9ac; no se atribuyen a etapas 0–2. El adaptador histórico de Wallet se conserva probado como biblioteca, no como otro producto. Se retira únicamente el despacho por hilos de campañas y se extraen las migraciones del constructor operativo. La limpieza v6 solo caduca entregas de avisos vencidos sin reenviarlas; no hay retención destructiva general de jobs, mensajes o historial. Documentación histórica en `docs/history/` no describe el funcionamiento vigente.
