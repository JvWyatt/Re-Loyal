# Validación del refinamiento — 7/12/2026

## Implementado sin sustituir la plataforma

- Menú modal nativo cerrado por defecto; contenido a ancho completo, navegación agrupada y nombres comerciales. Cerrar, Escape, foco inicial y retorno al botón activador.
- Identidad de cada local en cabecera y listado del administrador, usando el logo del programa. Cuentas/roles siguen independientes. Se incorporó el logo oficial `RL.png` de la raíz, sin modificaciones, junto al nombre exacto RE-LOYAL y como icono del navegador.
- Editor simplificado: esenciales visibles, arte/contraste en detalles; alcance real web/PNG/Google explicado. Conserva valores/recursos actuales. No cambia encuadre de banners existentes ni añade opciones Apple ficticias.
- Sellos personalizados solo con `--loyalty-tests`, confirmación, límite de meta e idempotencia. Canje, nuevo ciclo de pruebas, historial y totales acumulados; mismo ID de tarjeta/objeto Google. Un sello diario en uso normal sigue protegido por índice único.
- Clientes con filtros de progreso y envío segmentado Google: selección → redacción → revisión/confirmación, estado por destinatario, consentimiento Wallet separado, aislamiento, límites, concurrencia y conciliación sin reenviar resultados inciertos.

## Resultados

- **144 tests pasan**, 1 prueba histórica de integración real excluida deliberadamente.
- `pip check` y `git diff --check` limpios.
- **70 comprobaciones de Chromium**: diez páginas en 320/360/390/430/768/1280/1440 px; sin overflow horizontal, imágenes rotas ni excepciones JavaScript. Menú inicialmente cerrado y sin columna reservada, apertura/foco, Escape y retorno al activador verificados en los siete anchos.
- Recorrido navegador con DB temporal: login negocio → publicar → alta consumidor → siete sellos personalizados → recompensa → canje → nuevo ciclo → 0/7 en ciclo 2, conservando historial/estadísticas. Se probaron tarjeta/perfil móvil y panel del negocio.
- Contratos REST simulados: mensajes solo por objeto, aceptación, guardado comprobado, límites de 3 avisos/24 h y 10 mensajes, baja, conflictos de tenant, doble confirmación concurrente, timeout tras aceptación y GET sin reenvío. Un PATCH de sellos conserva los mensajes anteriores.
- Recorrido HTTP de mensajería REAL con transporte simulado: revisión no envía, confirmar exige CSRF/consentimiento, aceptación no se duplica al repetir POST. DEMO no llama al API ni simula aceptación.

## Conservación de datos reales del proyecto

Se migró la base de plataforma existente de v1 a v2 con copia `instance/platform.pre-v2.sqlite3`. Se compararon **todos los valores de todas las columnas existentes** antes/después: iguales, incluidos cuentas, IDs de Wallet y movimientos. `PRAGMA foreign_key_check` sin errores. Nuevos campos/canales no inscriben automáticamente al cliente en campañas.

SHA-256 de `.env`, JSON privado de credenciales y `instance/demo-mobile.sqlite3`: intactos. Configuración persistente continúa DEMO. No se crearon pases/clases nuevos ni se enviaron mensajes a Google durante esta etapa. Servidores temporales detenidos. Sin commit ni push.

## Pendiente de servicio/dispositivo/archivo externo

- Recepción y aspecto de una campaña en Google Wallet real: pendiente de prueba con pase guardado, usuario autorizado, consentimiento y notificaciones del dispositivo activadas. «Aceptado por Google» no se presenta como entregado/leído.
- Hosting HTTPS público para banners dinámicos: no configurado automáticamente; arte web/PNG permanece funcional. La recomendación Google actual de hero 1032×812 se documentó, sin reemplazar el banner histórico 1032×336 antes de validación visual en dispositivo.
- Apple Wallet: investigación realizada, sin integración de emisión/certificados/APNs; no hay botón de envío Apple.
- Logotipo oficial RE-LOYAL incorporado desde `RL.png`; el archivo original se conserva intacto.

Fuentes, diferencias y decisiones: [wallet-capabilities.md](wallet-capabilities.md). Inicio y flags: [README](../README.md).
