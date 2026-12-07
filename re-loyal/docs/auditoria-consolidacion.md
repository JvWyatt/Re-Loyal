# Auditoría integral y plan de consolidación — 7 de diciembre de 2026

**Estado: diagnóstico y propuesta para aprobación.** No se han cambiado funcionalidades, dependencias, configuración, datos ni recursos Wallet en esta fase. No se han arrancado servidores. Solo hay cambios de documentación: este informe, el README raíz con el procedimiento existente y una referencia desde la guía de la aplicación. No se hace commit ni push.

## 1. Alcance, evidencia y límites

Se han leído primero `documentacion/README.md`, `Google-Wallet.md` y `Diseno-Web.md`; después los módulos fuente, rutas, esquema/migraciones, plantillas, CSS/JS, dependencias, configuración de ejemplo, referencias entre símbolos y pruebas relevantes. Se inventariaron estáticamente 24 módulos Python de aplicación y 18 plantillas de plataforma. Las referencias a bibliotecas se comprobaron sin importar la fábrica contra la base operativa.

Se consultó el esquema Discovery oficial REST **v1, revisión 20261207**, junto con documentación específica de Loyalty, Pass Builder, personalización, imágenes, actualizaciones y mensajes. No se usó una guía de otro tipo de pase como garantía de comportamiento Loyalty.

Comprobaciones locales realizadas:

- Python del entorno: 3.14.4; `pip check`: sin dependencias rotas.
- `PYTHONDONTWRITEBYTECODE=1 TMPDIR=/tmp/opencode .venv/bin/python -B -m pytest -q -p no:cacheprovider -m 'not integration'`: **188 correctas, 1 fallida, 1 excluida**, 96,92 s.
- La fallida es `test_official_logo_is_exact_original`: falta `RL.png` en la raíz, no el PNG servido desde `static/images/`.
- SQLite activa, abierta en solo lectura: esquema v3, 17 tablas, `quick_check=ok`, cero errores de claves foráneas.
- Base piloto separada: `demo-mobile.sqlite3`, esquema propio con tres tablas, sin ruta activa localizada.
- `.env`, JSON configurado y DB con permisos 0600. Se comprobó presencia, no se expusieron valores secretos ni contenidos de la credencial.
- La comprobación de configuración propia del auditor encuentra DEMO, clave de sesión no persistente y sin orígenes públicos configurados. **No demuestra el entorno de una terminal ajena** que ejecute un override REAL.

No se realizaron llamadas autenticadas a Google, envíos, publicación, alteración de pases, migraciones de datos operativos ni comprobaciones en teléfono físico. No se ejecutó la integración real. Las consultas a documentación pública no consumen cuotas Wallet del emisor.

## 2. Conclusión ejecutiva

La base es aprovechable como **monolito modular Flask/Jinja**, no requiere una reconstrucción completa ni frontends por dispositivo. Ya hay una única aplicación HTTP registrada, pero conviven:

1. Código canónico nuevo que en gran parte sigue sin registrarse en Git.
2. Adaptadores históricos utilizados por pruebas, incluida la única prueba real marcada `integration`.
3. Una configuración que mezcla entorno, disponibilidad de Google y herramientas locales.
4. Procesamiento síncrono, comandos manuales e hilos web sin un worker operativo único.
5. Una vista previa web/PNG que no representa la plantilla nativa de Wallet.
6. Documentación de etapas sucesivas con afirmaciones que ya no son vigentes.

Prioridad: reproducibilidad e identidad de la versión, configuración segura y ejecución de tareas; después contrato de diseño/imágenes y mensajería; finalmente despliegue y ampliaciones.

## 3. Mapa actual: qué se ejecuta realmente

```text
app.py:main / create_app
  ├─ Config (.env de re-loyal/, variables exportadas tienen prioridad)
  ├─ web/security.py: red y cabeceras
  └─ web/__init__.py → web/platform.py:register_platform
       ├─ PlatformRepository: creación y migración automática
       ├─ PlatformService: cuentas, programas, tarjetas, movimientos y eventos
       ├─ WalletSync: clase/objeto, versiones, reintentos y bajas
       ├─ auth: /login, /logout
       ├─ admin: /admin/, crear/editar/gestionar local
       ├─ business: /business/... clientes, editor, sellos, campañas y ajustes
       └─ customer: /p/<slug>... alta, recuperación, pase, PNG y datos

WalletCampaigns → GoogleWallet.message → loyaltyObject.addMessage
WalletSync → GoogleWallet.sync_program / sync_card / revoke
GoogleWallet + jwt_service → OAuth REST / JWT RS256 de guardado
```

`WalletCampaigns.prepare()` (revisión de campaña) y `GoogleWallet.prepare()` (emisión histórica) **no son el mismo caso de uso**, aunque compartan nombre. Solo el primero se invoca desde las rutas actuales de campañas.

Las rutas antiguas de studio/piloto no están registradas. Las menciones a `/cards` o `/demo` en `_operator_path()` son residuos de política de red, no pantallas activas. `core/` está vacío. Los archivos marcados `D` por Git son borrados ya presentes antes de la auditoría; no se restauran ni eliminan otros por su apariencia.

### Causa verificable de versiones equivocadas

- `git ls-files` contiene principalmente el prototipo inicial; `web/`, `repositories/`, `domain/`, nuevos servicios y plantillas aparecen como no registrados. Un clon del commit no reproduce el árbol de trabajo actual.
- El servidor se arranca con `debug=False`: cambiar archivos no recarga módulos y plantillas ya cargados. Otro proceso en el mismo puerto impide iniciar la versión nueva.
- El banner actual indica modo y URL, pero no versión/build, PID o configuración efectiva.
- No se encontró service worker. Las cabeceras actuales son `Cache-Control: no-store`; no hay evidencia de una PWA activa que sea la causa de estas versiones antiguas.
- La prueba real opt-in cubre el adaptador histórico. Un resultado verde allí puede confundirse con validación del producto actual.

## 4. Clasificación por componente y dependencias

| Componente | Evidencia / responsabilidad | Decisión propuesta |
|---|---|---|
| `app.py`, fábrica y registro de blueprints | Entrada única vigente; CLI y web comparten composición | Conservar y refactorizar arranque/configuración |
| `web/auth.py`, `admin.py`, `business.py`, `customer.py` | Rutas HTTP canónicas | Conservar; retirar SQL directo de vistas gradualmente |
| `web/platform.py`, `web/security.py` | Rol, tenant, CSRF ligado al local, hosts, CSP y red | Conservar; separar política de entorno y despliegue |
| `PlatformService` | Reglas y SQL de múltiples áreas en una clase | Refactorizar por casos de uso, sin duplicar reglas |
| `PlatformRepository` | DB activa, FKs, transacciones y migraciones | Conservar datos; separar migraciones y lecturas/escrituras |
| `WalletSync` | IDs estables, versiones, leases y backoff | Conservar; integrar en ejecución supervisada |
| `WalletCampaigns` | Selección firmada, campañas, cuota y conciliación | Conservar núcleo; refactorizar entrega y retención |
| `GoogleWallet.sync_*`, `message`, `revoke`, `request` | Transporte real vigente | Consolidar con mapper único y errores estructurados |
| `jwt_service.save_link` | JWT RS256 por referencia al objeto | Conservar; no confundir JWT de guardado con OAuth |
| `card_service.qr_data` | Importado por rutas business/customer | Conservar y extraer a utilidad explícita antes de retirar el resto |
| `card_service.validate/identifiers`, `google_wallet.payloads/prepare` | Referencias encontradas en tests históricos; sin llamada HTTP canónica | Sustituir cobertura en pruebas vigentes; retirar solo después de verificar consumidores |
| `card_art.render_card` | Descarga PNG activa | Conservar como representación de descarga, no preview exacta de Google |
| `render_progress_art`, `/art/...` | Ruta pública de arte histórico aún registrada | Refactorizar o retirar tras auditar versiones y referencias externas; no borrar a ciegas |
| `notifications.py`, tablas WhatsApp | Cola/contrato real, sin proveedor; siempre bloqueada | Conservar datos/contrato si se aprueba futuro canal; no tratar como envío implementado |
| `templates/platform/`, `platform.css/js` | Única interfaz HTTP activa | Refactorizar a componentes y diseño Mobile First |
| `img/` | Logo predeterminado y recursos de versiones históricas | Conservar hasta comprobar referencias publicadas/históricas |
| `GOOGLE_WALLET_STAMP_*`, `secondary`, campos gráficos antiguos | Compatibilidad; algunos consumidos por arte/tests, no por editor vigente | Deprecar y consolidar; eliminar después de migrar referencias |
| `wallet_consent` | Persistido al alta; ya no autoriza envíos | Dato histórico: no reactivar, no inventar aceptación; decidir retención antes de retirar columna |
| `instance/platform.sqlite3` | Fuente operativa actual | Conservar, respaldar y migrar explícitamente |
| `instance/demo-mobile.sqlite3`, backups | Sin consumidor operativo localizado | Archivar con política de retención, no eliminar automáticamente |
| `static/images/RL.png`, `RL.svg`, referencia raíz ausente | PNG servido; SVG sin referencia activa localizada; test pide original raíz | Consolidar fuente gráfica con procedencia aprobada; no sustituir la marca |
| `docs/history/` e informes sucesivos | Evidencia de etapas, no contrato vigente | Archivar/indexar y señalar qué documento manda |
| `.venv`, `__pycache__`, `.pytest_cache` | Entorno y caché; no fuente de producto | Excluir de Git; no borrados masivos durante auditoría |
| `core/` vacío y aliases de seguridad sin rutas | Sin responsabilidad actual demostrada | Candidatos a retirar al cerrar pruebas de referencias |

## 5. Modos y entornos

### Comportamiento actual

| Operación | DEMO interno | REAL interno |
|---|---|---|
| Cuentas, programas, altas, sellos y canjes locales | Misma lógica y DB configurada | Misma lógica y DB configurada |
| Estado pendiente del pase | Se escribe `disabled` | Se escribe `pending` |
| Crear/actualizar clase y objeto | No llama a Google | REST real |
| Enlace firmado guardable | No disponible | Si objeto preparado y configuración válida |
| Seleccionar/redactar/revisar | Disponible; vista previa sin despacho | Misma selección; revisión persistida si destinatarios tienen pase guardado |
| Confirmar campaña | Bloqueado | Cola + hilo de fondo real |
| `--lan-test` | Permitido con restricciones adicionales | Rechazado por política interna |
| `--check-wallet` | Puede consultar Google igualmente | Puede consultar Google |
| Sellos de prueba | Solo flag explícito | Mismo flag, con efectos en pases reales |

DEMO no mantiene un segundo negocio ni simula aceptación. Es un bloqueo de capacidades externas. El transporte simulado vive en las pruebas (`Transport`/fixtures), no en una implementación paralela del producto. El **Demo Mode oficial del emisor Google** es independiente: condiciona cuentas de prueba y publicación, no obliga a desactivar nuestra aplicación local.

### Propuesta

- `APP_ENV=development|test|production` para políticas de entorno, **no reglas de fidelización distintas**.
- Desarrollo configurado con Google real, credencial y recursos de desarrollo, sin prefijos en cada ejecución. Si falta configuración, diagnóstico claro; no éxito ficticio ni fallback silencioso a un proveedor simulado.
- Pruebas automáticas con inyección explícita de transporte y DB temporal. El test real es opt-in, con transporte real y los mismos casos de uso.
- Producción con validación estricta de clave de sesión, dominios, TLS, proveedor de imágenes y herramientas de prueba deshabilitadas.
- `.env`/configuración por entorno, con precedencia inequívoca y un resumen saneado de configuración efectiva.
- Retirar gradualmente `GOOGLE_WALLET_MODE` mediante compatibilidad y advertencia documentadas. No hacer un reemplazo masivo sin migrar `disabled/pending`, rutas y tests.
- Datos de desarrollo nuevos separados de la DB operativa existente. Definir a qué entorno pertenece la instalación actual **antes** de habilitar tareas automáticas.
- Emisor o namespace de recursos separado para desarrollo cuando corresponda; namespaces solo para recursos nuevos, nunca renombrar IDs existentes.
- Eliminar la asociación artificial LAN=DEMO. Acceso móvil real mediante entorno HTTPS controlado, autenticación y política de red; no exposición insegura de Flask ni túneles automáticos.

## 6. Ejecución, dependencias y producción

Entrada actual oficial: desde `re-loyal/`, entorno virtual activado, `python app.py`. `--check-wallet`, `--seed-demo` y `--sync-wallet` son comandos auxiliares del mismo ejecutable. No se encontró otro punto HTTP activo ni archivos Docker/WSGI/supervisor/CI/lockfile.

Deficiencias:

- README raíz inexistente antes de esta fase; instrucciones repartidas.
- Rango amplio de dependencias, pytest mezclado con runtime y Python sin versión de soporte fijada.
- Clave de sesión efímera si falta `SECRET_KEY`: reiniciar invalida sesiones y firmas; varios procesos tendrían claves distintas.
- Cuentas iniciales solo mediante seed de contraseñas públicas ficticias; falta bootstrap seguro para producción.
- La inicialización de aplicación aplica migraciones; varios workers no deben competir para migrar.
- Campañas usan hilos daemon del servidor, pendientes de sincronización requieren petición/CLI y no existe scheduler permanente.
- Tras reinicio se conservan filas, pero no se ejecutan todos los trabajos automáticamente.
- El servidor Flask de desarrollo no es el despliegue de producción.

Objetivo: conservar **un solo comando oficial de desarrollo, `python app.py`**, que tras refactorización supervise web y worker local en primer plano, cierre ambos con Ctrl+C, informe build/entorno y falle si el puerto está ocupado. La lógica del worker será la misma que utiliza el despliegue, no otra versión de envío. En producción, WSGI y worker supervisados con una configuración de despliegue documentada; no ejecutar el servidor de desarrollo en internet. Los comandos/flags nuevos y el despliegue siguen pendientes de aprobación e implementación.

Añadir diagnóstico de versión/build, PID, entorno, modo del proveedor, alias de DB, disponibilidad de assets y worker; sin secretos ni rutas privadas en la interfaz pública. Recursos estáticos con versión de contenido/build. En desarrollo sin SW. No cambiar de puerto o iniciar un servidor en segundo plano automáticamente.

## 7. Datos, seguridad y escalabilidad

Conservar:

- Esquema multiempresa; FKs compuestas, queries parametrizadas y validación del actor.
- Contraseñas con hash y auth-tag que invalida sesiones tras cambio.
- CSRF en POST y token ligado al local administrado.
- Límite de sellos/meta y canje, operación idempotente y ciclo estable.
- Identificador QR opaco y autorización posterior del operador.
- Recuperación mediante teléfono + código privado, sin OTP ficticio.
- Movimiento local confirmado aunque Google falle; Wallet como proyección.
- Validación raster de uploads y protección SSRF de logos externos para PNG.
- Credenciales y bases excluidas de Git; archivos privados auditados con 0600.

Refactorizar:

- El repositorio usa `BEGIN IMMEDIATE` también para lecturas: serialización innecesaria a medida que crece la concurrencia. Separar conexiones de lectura de unidades de escritura y medir carga.
- `cards()` carga todos los clientes; filtros y paginación ocurren en Python. Trasladar consultas/paginación al repositorio sin perder selección de todo el conjunto.
- Las migraciones usan `executescript` y alteraciones dentro del constructor. Algunos pasos de esquema ocurren antes del backup de versión; probar interrupciones y asegurar backup realmente previo al primer cambio.
- Definir zona horaria del comercio: el día del sello depende hoy de la zona del servidor; no cambiar sin revisar historial y límites.
- No hay perfil de negocio autoservicio para correo/contraseña ni recuperación verificada de cuentas. No inventar esos flujos desde un cambio de UI.
- No hay trazabilidad uniforme de intentos externos ni de revisión de despliegue.
- Operaciones y archivos no comparten una transacción: un fallo puede dejar uploads sin referencia; hace falta reconciliación.

SQLite puede mantenerse inicialmente. PostgreSQL se decidirá por carga/concurrencia, operación y requisitos de despliegue, no por moda. No introducir microservicios o Redis sin necesidad demostrada; sí hace falta un ejecutor de trabajos supervisado y una cola durable definida.

## 8. Integración Google Wallet: revisión por capacidad

| Área | Implementación actual | Diagnóstico / destino |
|---|---|---|
| Clase y objeto | Clase estable por negocio; objeto estable por tarjeta | Correcto; preservar IDs y QR |
| OAuth / JWT | `AuthorizedSession` y JWT RS256 por referencia | Conservar; credenciales solo servidor |
| Guardado | `hasUsers` informado por Google; cacheado en DB y comprobado al enviar | Criterio vigente del destinatario: **solo pase guardado**, sin permiso adicional ni estado de sincronización |
| Titular / código | `accountName`, `accountId`; QR con ID opaco | Nativo correcto; advertir truncamiento visual de identificadores largos sin cambiar identidad |
| Sellos | `loyaltyPoints.balance.int` = acumulados; restantes en módulo | Centralizar semántica de proyección; no confundir campo nativo con un tipo Google «sello restante» |
| Recompensa | Texto + estado derivado, sin saldo secundario | Evaluar `secondaryLoyaltyPoints` para cantidad disponible; no usar `rewardsTier` para un premio |
| Logo / color | `programLogo`, `hexBackgroundColor` en clase | Correcto; preview debe respetar máscara/contraste Google |
| Hero | El adaptador vigente pone `heroImage=None` | El editor futuro debe añadir soporte real, no reutilizar el PNG vertical como preview Wallet |
| Imagen adicional | Objeto usa `wallet_reward_image`, pero el schema del editor no la genera | Trayecto incompleto/compatibilidad; consolidar en propiedad normalizada y mapper |
| Plantillas | No se genera `classTemplateInfo` | Se usa plantilla predeterminada; principal causa de divergencia con preview web |
| Campos propios | Módulos comunes/individuales con IDs | Válidos; reducir duplicación y usar nativos cuando proceda |
| Etiquetas | Titular/Tarjeta/Sellos definidos por adaptador | No existe configuración completa y centralizada de etiquetas |
| Enlaces | Solo enlace al programa si hay `PUBLIC_BASE_URL` | Sin editor de enlaces; añadir validación de esquemas y pertenencia |
| Mensajes | `addMessage` por objeto con `TEXT_AND_NOTIFY` | Nativo correcto, sin retención/variante TEXT/vigencia |
| Avisos de actualización | `NOTIFY_ON_UPDATE` en todos los PATCH de tarjeta | Solicitud demasiado general; separar cambios silenciosos y avisos relevantes |
| Proximidad | No se envía `merchantLocations` | Función nativa futura; Google decide avisos y requiere permisos de ubicación |
| Guardado/eliminación callbacks | No implementados | Evaluar callback verificado y conciliación; no asumir estado de notificaciones del dispositivo |
| Vinculación | No se generan `linkedObjectIds`/`linkedOfferIds` | No hace falta para fidelización básica; vinculación automática requiere decisión específica |
| Baja | Expira/redacta mismo objeto y revoca QR; cola durable | Conservar; no usar para limpiar mensajes |

No hay integración Apple Wallet, correo, SMS, RCS ni WhatsApp con envío. Ningún rediseño los convertirá en canales activos sin adaptadores y requisitos propios.

### Documentación: discrepancias y precauciones

- `documentacion/` mezcla síntesis, decisiones candidatas y un extracto REST. No es una especificación completa versionada de todas las capacidades. Registrar fuente, fecha y versión por decisión.
- Las filas propuestas «sellos restantes → loyaltyPoints» y «recompensas → secondaryLoyaltyPoints» son semántica del producto; Google no calcula el objetivo ni el canje.
- El **Pass Builder actual** muestra diseño Expressive, frentes/detalles y tonos claros/oscuros; sirve como referencia, no como renderer embebible que garantice píxel exacto. No soporta todas las propiedades de la API.
- La guía de imágenes actual recomienda hero **1032 × 812**, aproximadamente 5:4, no el banner histórico de 1032 × 336 generado en `render_progress_art`. El editor debe actualizar presets por versión y validar en dispositivo, no asumir una proporción vieja.
- La guía visual de imágenes menciona mínimos/recomendaciones de contenido diferentes de máximos de esquema. REST/Discovery limita `messages` a 10 y módulos mostrados a 10 por nivel; algunas páginas de plantillas mencionan otros límites. No tratar una recomendación de dos módulos como un máximo de la API.
- REST marca `infoModuleData` obsoleto, aunque sobrevivan referencias de diseño. No volver a introducirlo.
- `issuerName` puede quedar visualmente ignorado cuando existe `localizedIssuerName`, incluso si se parchea solo el primero. El mapper debe definir consistencia de variantes localizadas.
- La FAQ genérica contradice la guía específica de push de Loyalty; priorizar especificación específica + esquema y registrar la discrepancia.
- La guía de push contiene un párrafo de horarios de eventos/vuelos en la sección de actualizaciones. No convertirlo en condición de las tarjetas de fidelización sin confirmación específica.

## 9. Editor unificado propuesto

Un **contrato de diseño versionado** (`ProgramDesign`) y una **proyección dinámica** (`CardProjection`) alimentarán un único mapper. El transporte deja de construir diseños ad hoc.

```text
Formulario del comercio
       ↓ validación / normalización / revisión
ProgramDesign + CardProjection
       ↓ mapper único, probado contra REST
WalletProjection {classPatch, objectPatch, layout, assets}
       ├─ transporte Google
       ├─ preview principal y detalles, usando las mismas referencias
       └─ fixtures/golden tests y comparación con GET

PNG descargable: renderer propio sobre el mismo modelo, etiquetado como descarga,
no como captura exacta de Google Wallet.
```

Separación:

- Compartidos: nombre comercial/programa, logo, color, hero, filas, etiquetas y enlaces comunes → clase.
- Individuales: titular, código, QR, saldos y estado de recompensa → objeto.
- Configurables por comercio: marca, textos, etiquetas, enlaces y selección de una disposición compatible.
- Administrados por sistema: IDs, QR, cálculos, estado/canje, revisiones, firma y entrega.

| Término del editor | Destino oficial | Condición |
|---|---|---|
| Nombre del negocio / programa | `issuerName` / `programName` o variantes localizadas consistentes | Clase |
| Logotipo | `programLogo` | Asset público validado, máscara prevista |
| Color | `hexBackgroundColor` | No controles de color de texto nativo inexistentes |
| Imagen principal | `heroImage` | Preset/proporción vigentes; no lienzo libre |
| Titular / código | `accountName` / `accountId` | Dinámicos, no editables desde textos propios |
| Progreso principal | `loyaltyPoints` | Fijar significado acumulado/restante antes de migrar |
| Recompensas disponibles | `secondaryLoyaltyPoints`, si se aprueba esta representación | 0/1 según estado real, nunca canjeada como disponible |
| Filas principales | `classTemplateInfo.cardTemplateOverride` | Referencias a campos permitidos |
| Detalles | `detailsTemplateOverride` + `textModulesData` | Solo información sin equivalente nativo |
| Enlaces del negocio | `linksModuleData`, `appLinkData` según caso | No confundir esquema de enlace con texto libre |
| Código escaneable | `barcode` | Payload del sistema estable |

Resolver el significado del saldo mediante migración de **proyección**, no reescribir movimientos. Recomendación inicial: conservar saldo acumulado existente y previsualizarlo fielmente; si se aprueba mostrar restantes como saldo principal nativo, versionar el mapper y actualizar verificación de balance, etiquetas, tests y objetos sin cambiar ledger/QR.

Preview principal + detalles, escenarios de ejemplo sin PII (vacía, cerca de meta, recompensa pendiente, canjeada), imagen circular y hero reales, límites/recomendaciones identificados. No arrastre libre de cualquier elemento; sí bloques y filas compatibles. Mostrar qué depende de Google y comparar con capturas Android de versión identificada. El PNG actual no es prueba de fidelidad Wallet.

## 10. Imágenes: solución propuesta

La carga actual sí tiene archivo/arrastre, validación de tamaño y píxeles, decodificación y re-encodeado raster. Genera PNG UUID y miniatura de hasta 1200 px, registra propietario y sirve desde `/media`. Falta recorte por rol, dimensiones mínimas específicas, metadatos de rendiciones, referencia de uso, publicación a almacenamiento externo y limpieza segura.

**`PUBLIC_ASSET_BASE_URL` concatena una URL; no transfiere archivos a ese servidor.** Sin hosting real, publicar un logo local no lo vuelve accesible para Google. No se debe resolver con credenciales en URL ni con localhost.

Propuesta:

1. Un servicio AssetStore, implementación local + origen HTTPS configurado de desarrollo o almacenamiento de objetos dedicado.
2. La misma operación de upload válida para comercio y entorno; no pedir URL manual como recorrido normal.
3. Asset tipado (logo/hero/adicional), checksum/clave inmutable, proporciones/presets por versión, rendiciones accesibles.
4. Validación previa a publicar y comprobación de disponibilidad pública.
5. Registro de referencias en borrador, publicado, versiones y recursos externos; recogida de huérfanos con retención y modo informe antes de borrar.
6. No borrar un recurso por reemplazarlo en un solo formulario si una versión o pase aún lo referencia.

Las imágenes adicionales tienen recomendaciones distintas —p. ej. anchura 1860 px en la guía vigente—: el límite universal actual de 1200 px no debe reducir todos los tipos indiscriminadamente. Las URLs de logos deben ser públicas, pero datos privados y credenciales nunca lo son.

## 11. Comunicaciones y restricciones

| Canal / operación | Es parte de Wallet | Estado actual / propuesta |
|---|---|---|
| `TEXT` | Sí | No ofrecido hoy; añadir publicación sin aviso explícita |
| `TEXT_AND_NOTIFY` | Sí | Implementado; solicitud de push + mensaje en detalles |
| `notifyPreference` | Sí | Implementado en PATCH; separar de sincronización silenciosa |
| Proximidad | Sí, `merchantLocations` | No implementado; no equivale a una campaña a voluntad |
| Correo | No como envío general Wallet | Proveedor separado; posible enlace de guardado en correo |
| SMS | No | Proveedor separado; teléfono no equivale a permiso promocional |
| RCS for Business | No, API/servicio distintos | Requiere agente, disponibilidad, alta y políticas propias |
| WhatsApp | No | Solo contrato/outbox bloqueado, sin proveedor |
| Apple Wallet | Otra plataforma | No integrado; necesita diseño/adaptador independientes |

Cuota: Google documenta tres mensajes que solicitan push por pase en 24 h y límites para avisos por campos compatibles. No es una cuota de tres actualizaciones generales ni de `TEXT`. No hay exención ilimitada de desarrollo documentada. La ventana exacta y la relación precisa entre contadores de mensajes y actualizaciones no quedan completamente descritas en las fuentes consultadas: no prometer 3+3 ni reset a medianoche.

El contador local en `WalletCampaigns.deliver` cuenta `sending/accepted/unknown` desde `tick-86400` por tarjeta y bloquea antes del POST. No cuenta `NOTIFY_ON_UPDATE`, tiene una barrera adicional ante incertidumbre y no clasifica la causa de rechazo Google en detalle. Los fallidos definitivos no cuentan; lo incierto sí, incluso si un fallo ocurrió antes del POST. El máximo de 10 mensajes se comprueba en `GoogleWallet.message`. Título 28, cuerpo 160 y veto de enlaces son decisiones internas; no presentarlas como límites estrictos equivalentes a la API. Google sí permite enlaces relacionados, y sus recomendaciones visuales de texto son diferentes de estos límites de producto.

Objetivo: separar límite Google, límite preventivo interno y protección de duplicados. Permitir `TEXT` y actualización silenciosa aunque no se pueda pedir push. Una alternativa sin aviso requiere decisión explícita, no fallback silencioso. Parser saneado de errores y estados anteriores/posteriores al POST; no quitar protección de un resultado incierto solo para facilitar pruebas.

Retención propuesta, pendiente de aprobación: historial completo en administración; **un mensaje vigente propio por pase**, vigencia configurable mediante `displayInterval`, limpieza física posterior mediante PATCH del array y conservación de mensajes externos. Fin de visualización no significa eliminación del array. Reutilizar ID en addMessage no reemplaza ni asegura unicidad. No usar `validTimeInterval` del pase para caducar una comunicación.

Limpieza: inventario GET, copia de arrays clase/objeto, identificar IDs nuestros, conciliar incertidumbres, bloqueo frente a envíos concurrentes, PATCH solo del campo necesario y verificación GET. No tocar QR, titular, saldo o identidad. Conservar los recibos administrativos porque un mensaje retirado ya no sirve como única prueba de aceptación pasada.

## 12. Datos del cliente

Actual: nombre + teléfono obligatorio, unicidad por local y recuperación mediante teléfono + código privado. El teléfono se normaliza eliminando separadores y validando 8–15 dígitos, sin biblioteca de región/E.164 ni prueba de posesión. No existe email del cliente en la tabla activa; el email del validador histórico no significa que esta funcionalidad esté implementada.

Recomendación:

- Mantener nombre/teléfono inicialmente para no romper identificación y recuperación existentes.
- Añadir país/normalización E.164 solo tras analizar colisiones y sin completar prefijos de clientes antiguos por suposición.
- Email opcional cuando exista utilidad real y aviso de privacidad; no recopilarlo solo porque la columna sea fácil de añadir. No convertirlo en identidad verificada sin verificación.
- Consentimientos/preferences por canal y finalidad para futuros SMS/correo/RCS/WhatsApp; registro de versión/fecha y mecanismos de baja. No inferir autorización promocional del mero dato de contacto.
- Mantener la decisión vigente del producto para Wallet: pase guardado, sin casilla adicional propia. Los avisos del teléfono siguen bajo control de Google/usuario, no de una bandera inventada.
- Definir retención, acceso, exportación/borrado y tratamiento de backups antes de producción. No datos personales en QR ni pruebas con clientes reales.

## 13. Arquitectura objetivo y estructura

Un **monolito modular**, misma aplicación para todos los dispositivos y entornos. No hay justificación actual para React obligatorio, microservicios o aplicaciones nativas.

```text
README.md                         entrada oficial, instalación y ejecución
documentacion/                    biblioteca externa/síntesis, fuentes y fechas
re-loyal/
  app.py                          única composición y CLI de desarrollo
  config.py                       configuración validada por entorno
  domain/                         fidelización, diseños y proyecciones tipadas
  application/                    casos de uso: cuentas, programas, clientes,
                                  movimientos, publicación y comunicaciones
  infrastructure/
    persistence/                  repositorios y unidades de trabajo
    wallet/                       mapper, cliente REST, firma y errores
    assets/                       validación, rendiciones, almacenamiento
  workers/                        ejecutor durable compartido, sin reglas duplicadas
  web/                            blueprints, seguridad, view models
  templates/
    layouts/ components/ pages/    Jinja compartido por rol/tarea
  static/
    css/                          tokens, componentes, layouts
    js/                           navegación, editor, selección, scanner
    images/ vendor/               assets de identidad y dependencias trazadas
  migrations/                     versiones y pruebas de migración
  tests/
    unit/ contract/ http/ e2e/ integration/
  docs/                           referencia interna y ADR
  instance/ credentials/ .venv/   privados, no versionados
```

Es una estructura destino, **no carpetas ni entrypoints ya implementados**. Migrar por imports/adaptadores de compatibilidad temporales que delegan al código único; no copiar reglas a dos lugares. Mantener rutas e IDs externos. No mover `.env`, DB ni JSON privado automáticamente por reorganizar módulos.

Fuentes de verdad:

- DB/ledger para fidelización; programas publicados/revisiones para diseño activo.
- Contrato de diseño versionado + mapper para Wallet y preview.
- Configuración efectiva validada para entorno, no flags dispersos.
- Repositorios para persistencia, casos de uso para políticas, adaptadores para servicios externos.
- Tokens/macros para interfaz; un mapa de navegación por rol.
- Registro de jobs para efectos externos; no otra implementación de entrega en cada ruta/CLI.

## 14. Mobile First, diseño y PWA

Interfaz actual: responsive mediante ajustes sobre una base amplia; menú dialog, cabecera con marcas compitiendo, filtros largos, editor con preview delante del formulario en móvil, resumen con accesos repetidos y estados técnicos mezclados. No se encontraron manifest/SW/safe-area. La maqueta previa externa al repo es una propuesta, no interfaz implementada ni dirección aprobada automáticamente.

Propuesta: Inicio / Clientes / Sellos / Programa para negocio, cuenta en avatar; administrador centrado en Locales y contexto persistente al gestionar; cliente con tarjeta/datos sin navegación de gestión. Barra inferior móvil, rail adaptable y lateral expandida usando el mismo mapa de rutas. La guía proporcionada propone umbrales distintos de la maqueta anterior: seleccionar una política por contenido y validarla, no mantener dos juegos de breakpoints.

Design System con roles semánticos Material 3 (`primary`, `surface`, `on-surface`, `outline`, `error`), escala 4/8/12/16/24/32, fuente del sistema, iconografía única, objetivo táctil 48 px, contraste AA, foco, teclado y reduced motion. Componentes Jinja/CSS compartidos para estructura, campos, listas, estados, selección, diálogos y paneles inferiores. Una acción principal por contexto. Marca del comercio separada de marca de plataforma y cuenta.

PWA por etapas: manifest/iconos/standalone; SW solo si hay necesidad concreta. Sin SW durante desarrollo, recursos con build/hash, aviso de nueva versión y actualización sin perder borradores. No cachear HTML/API autenticada ni códigos privados, y nunca encolar offline sellos/canjes/envíos. No existe un prompt de instalación universal iOS. HTTPS controlado es requisito para experiencia móvil/cámara/PWA; el modo REAL no exige que el operador use un teléfono Android si la operación es web, pero la visualización nativa Google debe probarse en un dispositivo compatible.

## 15. Pruebas y criterios transversales

| Nivel | Alcance / criterio de aceptación |
|---|---|
| Unitarias | Reglas de sellos/canjes, cálculos, normalización, diseño y mappers deterministas |
| Contrato REST | Payloads contra esquema oficial versionado; errores/cuotas, arrays, localización y límites |
| HTTP | Login/CSRF/roles/local, CRUD permitido, filtros, selección entre páginas, revisión/confirmación |
| Persistencia | Migración desde cada versión, corte/interrupción, rollback, backup/restauración, FK e idempotencia |
| Worker | Reinicio, recuperación de lease, dos workers, resultados inciertos sin repost, limpieza concurrente |
| Imágenes | Archivo válido/hostil, tamaño/píxeles, proporciones, almacenamiento público, cambio y huérfanos |
| E2E | Inicio correcto y build visible, rutas canónicas, estado de selección, scanner/foto, formulario y resultado |
| Responsive/accesibilidad | 320/375/390/600/768/1024/1440 px, landscape, teclado virtual, zoom, foco y lectores de pantalla |
| Integración real | Emisor/recursos/cuentas de desarrollo, alta canónica, mismo objeto en sello/canje/diseño, GET y confirmación del dispositivo por separado |
| Fidelidad visual | Mismo diseño/revisión, datos ficticios, frente/detalles, tonos/versión Wallet identificados; diferencias explicadas y aceptadas |
| Despliegue | Clave persistente, bootstrap no demo, migración única, servicios supervisados, HTTPS, backups y observabilidad |

Mocks: misma aplicación/contratos, sin red real y con DB temporal. Integración real: etiqueta y autorización explícitas, nunca incluida por accidente. Simulación de cuotas con reloj virtual, no saltarse límites de Google. La futura simulación administrativa, si se aprueba, debe estar etiquetada y aislada; no crear una segunda aplicación o estados falsos de entrega real.

## 16. Migración y fases de implementación propuestas

| Fase | Entrega | Criterio verificable |
|---|---|---|
| 0 — Aprobación y baseline | Revisar inventario, Git, recursos y entornos | No se pierde trabajo no registrado; origen del logo resuelto; baseline reproducible aprobado |
| 1 — Ejecución/configuración | Un comando, validación por entorno, versión/build visible, dependencias fijadas y README vigente | Clon de revisión aprobada instala/arranca; distingue DB/proveedor; Ctrl+C detiene procesos propios |
| 2 — Persistencia/jobs | Migraciones explícitas, lecturas sin lock escritor, ejecutor supervisado | Corte/reinicio no duplica efectos; backups restaurables; DB/IDs/ciclos previos conservados |
| 3 — Contrato Wallet/editor | Diseño versionado, mapper único y preview de frente/detalles | Mismo campo del editor genera propiedad REST y vista previa; no controles ficticios |
| 4 — Imágenes | AssetStore, presets y URLs reales de desarrollo/despliegue | Upload sin URL manual; Google puede recuperar la imagen; no borra recursos referenciados |
| 5 — Comunicaciones | TEXT/push/silencioso, cuota/error distinguidos y retención | Datos actualizables sin push; un mensaje propio vigente; limpieza no altera saldo/QR |
| 6 — UI/UX | Componentes, navegación y todas las pantallas | Misma aplicación en móvil/tablet/escritorio; selección y reglas intactas; accesibilidad |
| 7 — PWA/operación | Instalación, versión y despliegue documentados | No sirve bundles antiguos; no hay operaciones sensibles offline; HTTPS y sesión correctos |
| 8 — Retirada verificada | Migrar tests históricos, retirar compatibilidad y archivar docs | Sin imports/rutas/URLs referenciando lo retirado; un único flujo por caso de uso |

No eliminar lo histórico al principio para conseguir una apariencia de orden. Primero transferir su cobertura, comprobar referencias en DB/versiones/Google y definir conservación. Una retirada de endpoint público puede necesitar compatibilidad y deprecación temporal, no borrado inmediato.

Antes de cambiar datos: inventario de archivos/DB/clases/objetos, backup consistente, prueba de restauración y ensayo en copia. Migraciones aditivas/versionadas cuando sea posible; conservar IDs, QR, teléfono, hashes de recuperación, ledger y estado de recompensas. El rollback local no revierte automáticamente Google; guardar snapshots/diffs de proyección y plan de reparación, no restaurar un saldo antiguo en un pase sin revisar movimientos posteriores.

## 17. Riesgos y decisiones pendientes

**Prioridad crítica:** código operativo sin registrar; clave de sesión efímera; arranque/migración no preparados para múltiples procesos; diferencia entre prueba real histórica y producto canónico. Resolver antes de afirmar reproducibilidad o producción.

**Alta:** worker no durable como proceso, imágenes locales sin publicación, preview divergente, retención/quota mezcladas, documentación superada y separación de entornos/datos.

**Decisiones para aprobación:** conservar monolito; significado nativo de saldo acumulado/restante; cantidad de recompensas disponibles; política de un mensaje vigente/vigencia; proveedor HTTPS de assets de desarrollo; pertenencia de DB/recursos actuales a un entorno; país/normalización y utilidad de email opcional; mapa de navegación/Design System; estrategia de worker y despliegue. Elegir backend de almacenamiento/despliegue sin credenciales nuevas inventadas.

## 18. Documentación interna a consolidar

README raíz operativo; índice docs; arquitectura y diagrama de dependencias; modelo/migraciones; configuración/entornos; ejecución/worker/despliegue; contrato del editor y tabla de campos; assets; comunicaciones/cuotas; sistema de diseño/navegación; pruebas/validación real; ADR con decisión, alternativas, fuente/versión y consecuencias.

Contradicciones verificadas: `docs/architecture.md` conserva frases de «no proceso de fondo» aunque campañas usan thread; «no descargar URLs» aunque PNG usa `public_image`; permiso Wallet aunque ya no se exige. Los informes de pruebas son históricos y no un estado actual de CI. Conservarlos como evidencia fechada y crear una referencia vigente, no añadir otra implementación para hacerlos coincidir.

## 19. Referencias externas contrastadas

- Discovery REST v1, revisión 20261207: https://walletobjects.googleapis.com/$discovery/rest?version=v1
- LoyaltyClass: https://developers.google.com/wallet/reference/rest/v1/loyaltyclass
- LoyaltyObject: https://developers.google.com/wallet/reference/rest/v1/loyaltyobject
- Pass Builder: https://developers.google.com/wallet/retail/loyalty-cards/resources/pass-builder
- Personalización: https://developers.google.com/wallet/retail/loyalty-cards/use-cases/pass-customization
- Plantillas: https://developers.google.com/wallet/retail/loyalty-cards/resources/template
- Imágenes y marca: https://developers.google.com/wallet/retail/loyalty-cards/resources/brand-guidelines
- Actualizaciones/arrays: https://developers.google.com/wallet/retail/loyalty-cards/use-cases/updates
- Push y proximidad: https://developers.google.com/wallet/retail/loyalty-cards/use-cases/trigger-push-notifications
- Message: https://developers.google.com/wallet/reference/rest/v1/Message
- Publicación Google: https://developers.google.com/wallet/retail/loyalty-cards/getting-started/request-publishing-access
- RCS, servicio distinto: https://developers.google.com/business-communications/rcs-business-messaging/guides/get-started/how-it-works
- Referencias de Material 3, responsive, PWA y WCAG: índice en `documentacion/Diseno-Web.md`. La página M3 consultada no entregó contenido textual verificable con el lector: no se afirma haber auditado exhaustivamente toda su documentación.

Las recomendaciones visuales se validarán en dispositivos. No confundir esquema permitido, recomendación de legibilidad, decisión de producto y comportamiento efectivo del renderer.
