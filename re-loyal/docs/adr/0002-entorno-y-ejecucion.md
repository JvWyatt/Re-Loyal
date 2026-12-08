# ADR 0002 — Una aplicación, entorno explícito y versión verificable

Estado: implementado en etapa 1.

`APP_ENV` distingue development, test y production. El proceso real, que lee
configuración del sistema/.env, usa development por defecto y Google real.
`GOOGLE_WALLET_MODE=demo` recibido de configuración histórica se anuncia como
legado y no deshabilita Google en desarrollo. No se edita el `.env` existente.

`Config(dict)` es inyección explícita de prueba; sin APP_ENV usa test y conserva
compatibilidad con fixtures demo/real. Los dobles de transporte se inyectan en
tests y no son un proveedor simulado oculto del producto. El servidor CLI rechaza
APP_ENV=test y no sirve producción con el servidor de desarrollo.

La validación de arranque es local (configuración y clave RSA); OAuth sigue siendo
una comprobación explícita `--check-wallet`, nunca una promesa de autorización.
`--check-config` no migra, no crea DB, no arranca servicios ni llama a Google.

Sin SECRET_KEY en desarrollo, se crea una única clave privada persistente junto
a la DB, `session.key`, con 0600. No se regenera en cada proceso. Producción exige
SECRET_KEY explícita y estable. Una configuración inyectada de test nunca crea
esa clave privada automáticamente.

El build es un hash de las fuentes/plantillas/estáticos, no de los datos o secretos,
por lo que identifica también cambios no confirmados en Git. Consola: build, PID,
entorno, proveedor y DB activa. HTTP: X-RELOYAL-Build y /healthz; la UI muestra el
build y versiona CSS/JS. No se exponen rutas privadas en el endpoint de salud.

El comando oficial sigue siendo `python app.py`, en primer plano. Lock del SO por
base para el proceso web; comprobación de puerto; ni matar copias ajenas ni cambiar
puerto silenciosamente. El mismo lock queda liberado al morir el propietario.
El worker supervisado se conecta a este ciclo de vida en etapa 2.
