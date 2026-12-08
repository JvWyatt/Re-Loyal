# ADR 0004 — Producto visible, contrato Wallet y PWA

Estado: autorizado por el propietario tras validar etapas 0–2; implementado.

## Decisiones

- Conservar Flask/Jinja y una aplicación. AppShell compartido, tokens CSS y SVG
  locales reutilizables; no introducir un framework/frontend independiente.
- Una navegación de cinco destinos: Inicio, Clientes, Sellos, Programa y Compartir
  (ajuste solicitado el 8/12: sustituye Más). Iconos con nombres accesibles en
  teléfonos, etiquetas visibles en lateral desde 840 px. Solo el logo del negocio
  abre el perfil; conexión/instalación y salida se encuentran desde ese perfil.
  Inicio ofrece una visualización agregada, no otra lista de clientes ni editor.
- Mantener marca PNG canónica intacta, fondo claro, verde profundo y acento lima.
  No descargar fuentes, iconos o scripts desde CDNs. Respetar teclado, foco,
  targets de 48 px en controles, safe areas y preferencias de movimiento.
- El JSON del programa es el contrato normalizado. `services/wallet_design.py`
  es el mapper de representación: payloads oficiales y modelo para Jinja/PNG.
  Se descarta una vista previa con lógica duplicada de balances en JavaScript;
  el editor pide fragmentos HTML al mismo mapper, sin guardar ni sincronizar.
- Campos nativos `loyaltyPoints` = sellos restantes, `secondaryLoyaltyPoints` =
  recompensas disponibles. Es representación, no cambio del ledger. Dos órdenes
  de filas documentadas, sin posicionamiento libre. Logo, color, hero opcional,
  imagen de recompensa en detalles y campos informativos del programa.
- Google controla tipografía, contraste y disposición por versión/dispositivo;
  la vista previa es aproximada, no una captura exacta de Android. Pass Builder
  se toma como referencia del modelo de campos, no se incrusta ni se ofrece JSON
  al comercio. La comprobación de aspecto final en Wallet real sigue pendiente.
- Carga raster desde dispositivo/arrastre, re-encode PNG, orientación EXIF,
  recorte central de hero 1032×336 (política de presentación, no límite API),
  IDs inmutables y comprobación de propiedad del tenant. Sin URLs manuales en
  el editor. La aplicación sirve `/media`; WalletSync compone URLs desde el
  origen de assets o el origen público HTTPS de la misma aplicación. No se
  inventa hosting público: habilitar DNS/TLS/despliegue necesita al propietario.
- Cambios de saldo/diseño son silenciosos. Los mensajes permiten TEXT o
  TEXT_AND_NOTIFY, sin equiparar solicitud push con recepción. Solo has_users
  determina disponibilidad del destinatario; no hay consentimiento extra.
- Un mensaje propio vigente: eliminar únicamente IDs y contenido antiguos acreditados
  por destinatario/tenant en nuestro historial, nunca por prefijo. Conservar mensajes
  ajenos y no tocar saldo/QR al limpiar. Si se pierde respuesta, reconciliar por
  GET y completar limpieza; jamás repetir POST a ciegas. El historial local se
  conserva con paginación, sujeto al borrado explícito de clientes ya existente.
- PWA de la misma aplicación: manifest, iconos derivados del PNG sin alterarlo,
  instalación según navegador y modo standalone. Service worker solo registrado
  en producción; desarrollo elimina únicamente registros/cachés propios. Nunca
  cachear HTML autenticado ni encolar POST/canjes/sellos offline. El único caché
  contiene una página offline sin datos y los iconos públicos. Actualización
  explícita, no recarga silenciosa de un formulario de edición.

## Migración y seguridad de operación

Esquema v5 añade solo `wallet_campaigns.message_type`; filas históricas mantienen
TEXT_AND_NOTIFY. Backup por versión, sin adopción masiva ni cambios del ledger.
No se ejecuta migración contra la DB operativa durante implementación. El CLI
oficial migra bajo lock antes de servir, igual que en etapa 2.

Antes del cambio se crea un respaldo privado pre-visual junto a los respaldos
ignorados, con snapshot de fuente f10846a y SQLite consistente. No se sobrescribe
.env, credencial ni se opera sobre Google. No se despliega ni se añade proveedor.

## Fuentes y límites

Consultadas `documentacion/Google-Wallet.md`, `documentacion/Diseno-Web.md`, REST
Discovery v1 y guía oficial Loyalty de plantillas:
https://developers.google.com/wallet/retail/loyalty-cards/resources/template
https://developers.google.com/wallet/retail/loyalty-cards/resources/pass-builder
https://walletobjects.googleapis.com/$discovery/rest?version=v1

El Pass Builder actual muestra Expressive Pass: logo/hero, barcode, balances
primario/secundario y datos de miembro; permite probar tonos claros/oscuros, que
no se exponen aquí como un control garantizado del renderer Google. Se toman esas
regiones/campos como referencia; la disposición final puede variar entre Android,
web y versiones. No se afirma que usar su herramienta emita un pase real.

Discovery define campos nativos, plantillas y TEXT/TEXT_AND_NOTIFY; longitudes de
etiquetas son recomendaciones, no nuevas restricciones de producto. REST limita
messages a diez aunque la guía de renderizado mencione otras cantidades: no se
usa un límite visual para eludir el contrato API. No se hacen llamadas autenticadas
durante estas comprobaciones. Cuota de avisos y ajustes del usuario siguen vigentes.
