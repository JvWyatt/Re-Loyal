# Auditoría y decisiones — 2026-12-06

Flask/Jinja, SQLite piloto, QR con qrcode/Pillow; sin cuentas multiempresa. `web/` separaba experiencias pero dependía de un programa constante y loopback. Base piloto: 1 cliente, 0 sellos/canjes; se conserva intacta, sin migración automática.

Wallet funcional: `google_wallet.py` valida RSA, fija endpoints, usa OAuth AuthorizedSession, errores seguros, GET/POST con comprobación estricta de identidad. `jwt_service.py` firma RS256 por referencia al objeto. Se conservan ambos. Las cuatro imágenes locales/GitHub respondieron 200 PNG. Credenciales, .env y SQLite privados no se sirven ni versionan.

Prueba histórica: clase `3388000000023206440.reloyal-demo-14158d15d9125593817d916ad8d1de6e-ebcbc4b11e5bdcf4fb37dbde7803e2e3` aprobada, pero descripción «k», recompensa «un cafe», meta 8. NO es plantilla del piloto de 7. Objeto `3388000000023206440.test-reloyal-fea9ba3f4482402ca462b5aa611a8940`, GET 200 active; enlace redirigió al login. Eso no prueba guardado por consumidor. No se modifica ni elimina.

## Decisiones
Una aplicación Flask canónica; SQLite versionada de plataforma independiente de datos ficticios anteriores; contraseñas scrypt, roles admin/business, consultas con tenant y FKs compuestas. Un programa por negocio en esta versión. Borrador separado de publicación. IDs Wallet persistentes por programa/tarjeta. Nunca recrear por sello.

DB fuente de verdad. Outbox Wallet versionada y eventos/notificaciones escritos en la transacción del movimiento; sincronización posterior con reintentos/leases. Sin transacciones SQLite durante llamadas Google. WhatsApp bloqueado sin proveedor; nunca fingir envíos.

Recuperación: teléfono + secreto entregado al alta. No se afirma SMS/OTP ni posesión del teléfono. Cambio de teléfono requiere secreto. Rate limiting. QR identifica, no autoriza ni revela titular.

Referencias oficiales consultadas: https://developers.google.com/wallet/reference/rest/v1/loyaltyobject y https://developers.google.com/wallet/retail/loyalty-cards/use-cases/updates . Admiten loyaltyPoints, textModulesData y heroImage. Imagen compuesta versionada y sin PII solo con PUBLIC_ASSET_BASE_URL HTTPS accesible a Google. PATCH de clase con UNDER_REVIEW al publicar cambios; nueva emisión espera aprobación. hasUsers de GET distingue pase guardado de objeto preparado. Notificaciones Google best effort.

LAN explícita conserva DEMO sin emisión. REAL local usa recursos HTTPS externos; Google no puede leer localhost/LAN. Cámara BarcodeDetector necesita navegador/contexto seguro; alternativa manual. Antes de internet: WSGI/TLS, privacidad, OTP/proveedor y operación/backups.
