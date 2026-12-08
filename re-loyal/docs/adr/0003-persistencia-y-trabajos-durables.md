# ADR 0003 — SQLite versionada y outbox durable

Estado: implementado en etapa 2. No introduce tecnologías adicionales.

## Patrón elegido y alternativa descartada

Outbox SQLite en la misma transacción del caso de uso, con un dispatcher único y
worker local supervisado. Se descartan los hilos daemon por campaña y la llamada
remota desde HTTP: no sobreviven al reinicio ni garantizan registrar el trabajo
junto al movimiento. Redis/Celery no se justifican para este monolito local.

## Persistencia

- Esquemas históricos extraídos a `repositories/schema.py`; migrador en
  `repositories/migrations.py`, versión actual 4.
- DDL y user_version por transacción; no usar executescript con commit implícito.
- Backup API consistente antes de cada upgrade de una DB existente, permisos
  0600 y quick_check; no sobrescribir snapshots. Foreign-key check antes del commit.
- WAL y conexiones cortas; `read()` es query-only/BEGIN, escrituras BEGIN IMMEDIATE.
- Fábricas Flask/WSGI no migran bases operativas. Desarrollo adquiere lock web,
  comprueba puerto y migra antes de web/worker. `--migrate` separa mantenimiento.
- `PlatformRepository(initialize=True)` se conserva para fixtures directas
  históricas; `PlatformService` solo lo permite con configuración test explícita.

## Cola y procesamiento

`wallet_jobs`: tipo program/card/revoke/message, tenant, IDs, payload mínimo sin
nombre/teléfono, clave única, estado, intentos, disponibilidad, lease y propietario.
Los cambios de dominio y enqueue son atómicos: publicación, alta, movimiento,
ciclo, perfil, baja y confirmación. La baja cancela trabajos de tarjeta/mensaje.

Claim atómico y fencing del propietario al finalizar. Lease de job de 15 minutos,
reintento exponencial de 60 s a 1 h, máximo de ocho fallos de procesamiento. Se
proyecta siempre el estado actual; WalletSync conserva su comprobación optimista
de versión/revisión y lease de programa. Bajas dirigidas por ID, no barrido global.

Confirmar una campaña no dispara un hilo: genera un job por destinatario. El
dispatcher reutiliza WalletCampaigns.deliver; los estados sending/unknown se
reconcilian mediante GET. Si no aparece el mensaje, queda uncertain/unknown para
revisión, nunca se repite POST automáticamente. Aceptación Google no prueba push.
Google no garantiza unicidad del ID de mensaje: no se promete exactly-once remoto.

No se crean jobs para todo el historial al arrancar o migrar. `--sync-wallet` es
adopción explícita de hasta 25 pendientes sin trabajo activo, no envío inmediato;
el siguiente worker sí los procesa. Los jobs nuevos ya registrados se recuperan.
No se implementa retención ni limpieza de mensajes en esta etapa.

## Ciclo de vida

`python app.py`: padre web y un hijo no daemon; locks del SO por DB/rol, handshake,
heartbeat, fallo del worker detiene web, Ctrl+C/SIGTERM cierran ambos. Pipes de
control sin mutex compartido evitan bloquear el cierre si el hijo muere abruptamente.
La pérdida del padre cierra el pipe y el hijo deja de adquirir trabajos. Si una
llamada no termina en 35 s, el padre termina solo su hijo; los leases protegen la
recuperación posterior. No se mata a procesos ajenos ni se cambia puerto solo.

Para futuro WSGI: migrar antes de servir y supervisar `python app.py --worker`
foreground por separado. No es un despliegue implementado/certificado. Los tests
deterministas pueden ejecutar el mismo dispatcher en línea con adaptadores
inyectados; no existe un segundo camino de envío simulado en el producto.

## Límites y fuentes

Sin promesas de entrega/read, sin adopción silenciosa de históricos, sin ejecución
masiva Google durante implementación. Elegibilidad: solo `has_users`, no permiso
Wallet adicional ni condición de wallet_state. UI/hosting/editor/PWA se posponen.

Referencias: `documentacion/Google-Wallet.md` §§4–5 y documentación oficial enlazada
de actualizaciones, addMessage y notificaciones Loyalty; esquema REST revisado en
auditoría, revisión 20261207. Cuotas Google son límites del proveedor; backoff,
leases y ocho intentos son políticas técnicas locales, no requisitos oficiales.
