# Arquitectura de plataforma

## Gestión cotidiana (esquema v3)

La etapa actual mantiene Flask y los servicios existentes. Admin puede seleccionar un local en su sesión sin cambiar de rol; `g.business_id` delimita las vistas y CSRF ligado al contexto impide escrituras entre pestañas/locales. `authorize_operator` admite al dueño o administrador y registra su ID real.

El borrado local es transaccional y completo; solo una cola `wallet_revocations` sin nombre/teléfono conserva IDs mínimos para expirar/redactar el objeto externo. Comparte el lease del programa con emisión/sincronización y se reintenta por UI/CLI. Los mensajes en curso bloquean temporalmente el borrado. La migración v2→v3 añade esta cola y distingue ciclos normales de pruebas, con backup pre-v3.

Los ciclos normales empiezan explícitamente después de entregar la recompensa. El saldo no supera la meta ni se reinicia mientras haya recompensa pendiente. El límite diario también cruza ciclos. Historial, métricas e ID Wallet sobreviven al cambio de ciclo.

El editor actual no expone imágenes de sellos ni color de texto nativo Google. Logo/fondo y módulos adicionales se publican desde el mismo formulario y se aplican a clase/objetos existentes. Se limpian imágenes heredadas que pudieran tapar el color. El PNG y la web usan composición mínima. Ver [mapa UI](ui-map.md), [capacidades actuales](wallet-daily-design.md) y [validación](verification-daily.md).

Los informes de refinamiento siguientes describen etapas anteriores, no la restricción actual de ciclos ni las opciones retiradas del editor.

Refinamiento del 7/12/2026: se mantiene la misma aplicación y las mismas responsabilidades. El esquema v2 añade cantidades y ciclos auditados, consentimiento específico y campañas Google Wallet. La migración hace una copia pre-v2 y conserva registros/IDs previos. El menú es un dialog nativo oculto por defecto; la identidad del local permanece visible.

`services/wallet_campaigns.py` encapsula segmentación, revisión persistente, confirmación, leases y cuota de mensajes por tarjeta. Envía por LoyaltyObject.addMessage y no por clase. Un resultado incierto no reintenta POST: permite reconciliar por GET. Los PATCH de progreso no incluyen `messages`, por lo que no eliminan campañas anteriores. No hay implementación Apple ni simulación de envíos en DEMO. Véase [capacidades](wallet-capabilities.md).

En uso normal se mantiene un sello al día. Solo `--loyalty-tests` permite cantidades personalizadas y un siguiente ciclo tras canjear, con idempotencia por operación y registro de pruebas. Historial y estadísticas sobreviven al cambio de ciclo. El objeto Wallet no se reemplaza.

## Un único recorrido

`app.py` compone Flask y CLI; `web/platform.py` registra autenticación, admin, negocio y consumidor. No registra studio manual ni el piloto viejo. Las URLs canónicas son `/login`, `/admin/`, `/business/...`, `/p/<slug>...`.

```
web/auth.py, admin.py, business.py, customer.py   HTTP y permisos
web/security.py, platform.py                    CSRF, red, cabeceras, roles
domain/program.py                              validación de datos/diseño
services/platform_service.py                    casos de uso y transacciones
repositories/platform.py                        conexión, migración v2, FKs/índices
services/google_wallet.py, jwt_service.py        transporte y firma reutilizados
services/wallet_sync.py                         outbox/versiones/leases/reintentos
services/wallet_campaigns.py                    mensajes Google segmentados y auditados
services/card_art.py                            PNG web y banner público sin PII
services/notifications.py                       contrato proveedor/plantillas/cola
templates/platform/, static/{css,js}/platform.*  única interfaz
```

SQLite es suficiente para la prueba local. No se introducen ORM, Redis o workers distribuidos. El servicio ejecuta SQL parametrizado dentro de unidades transaccionales del repositorio; la lógica de fidelización no vive en vistas ni en Wallet. FKs compuestas relacionan movimiento/evento con la tarjeta y negocio correctos. No se confía en business_id proporcionado por formularios; viene de la cuenta autenticada o de la URL pública resuelta en servidor.

## Publicación

Un programa por negocio: `draft` separado de `published`, contador de revisión y copias inmutables en `program_versions` para banners versionados. Cambiar la meta con tarjetas emitidas se rechaza. Cambios de marca/recompensa/condiciones se publican sin borrar sellos. Clase Wallet estable del programa; objetos individuales estables por tarjeta. No se adoptan clases antiguas por nombre del negocio.

## Transacción y sincronización

El alta/movimiento inserta tarjeta/historial, evento/cola de notificación y versión pendiente en una transacción SQLite. La llamada Google sucede después del commit. Un lease por programa serializa sincronizaciones. Cada PATCH usa un snapshot de versión; si cambia tarjeta o revisión durante la llamada, permanece pendiente. Backoff y reintento por CLI/dashboard. No hay un proceso de fondo oculto. La publicación sincroniza la clase; los objetos existentes se marcan pendientes para procesarlos.

`wallet_state` y `wallet_version` describen preparación/sincronización; `has_users` únicamente refleja lo que Google informó sobre guardado. No se confunde «clic», «objeto creado» y «agregado a la cuenta».

## Identidad y privacidad

Contraseñas scrypt, sesión firmada HttpOnly/SameSite, CSRF en todos los POST, rate limits persistentes. No OTP ficticio: código privado + teléfono para recuperación, código obligatorio al cambiar teléfono. Consentimiento comercial separado y auditado; bajas bloquean mensajes pendientes. QR individual no es un bearer token ni permite modificaciones. Uploads solo raster decodificados/re-encodeados, límite de tamaño/píxeles, propiedad del tenant; no se descargan URLs remotas desde el servidor.

DEMO local no hace llamadas Google. LAN opt-in privada solo DEMO y áreas operativas restringidas a loopback además de login. REAL local con logo público existente funciona; banners subidos requieren URL HTTPS pública. Seguridad comercial, proveedores OTP/mensajería, hosting y despliegue quedan explícitamente fuera del entorno local.

## Conservación y limpieza

Base piloto, credenciales, `.env`, recursos gráficos y recursos Google antiguos intactos. Se eliminaron vistas/servicios/repositorio del piloto y studio, CSS/JS obsoletos y aliases manuales; se sustituyeron sus pruebas HTTP por las del producto. El adaptador histórico de Wallet/validación se conserva probado como compatibilidad de biblioteca, pero no está expuesto como otro producto. Documentación histórica en `docs/history/` no describe el comportamiento actual.
