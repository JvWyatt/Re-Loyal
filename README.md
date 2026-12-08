# RE-LOYAL

Una aplicación web de fidelización para administrador, negocios y clientes, con Flask/Jinja, SQLite y Google Wallet Loyalty Cards.

## Estado y referencia oficial

**La consolidación de etapas 0–2 está implementada; el proyecto no está certificado para producción.** La aplicación vigente se encuentra en `re-loyal/`. Este README es el punto de entrada. El [informe de etapas 0–2](re-loyal/docs/consolidacion-etapas-0-2.md) describe los cambios comprobados; la [auditoría previa](re-loyal/docs/auditoria-consolidacion.md) conserva el diagnóstico histórico, no instrucciones alternativas de ejecución.

La biblioteca `documentacion/` es referencia técnica, **no una aplicación ejecutable**. Contiene síntesis y extractos; las propiedades externas se contrastan con la documentación oficial y el esquema REST vigente.

```text
re-loyal/app.py → web/platform.py → rutas de autenticación, admin, negocio y cliente
                                 → servicios → repositorio SQLite
                                 → outbox SQLite → worker supervisado
                                                 → WalletSync / WalletCampaigns → Google Wallet
```

No existe un frontend móvil separado. `templates/platform/` y `static/{css,js}/platform.*` son la interfaz activa. El adaptador histórico `GoogleWallet.prepare()` no es el flujo de emisión de la aplicación actual.

## Requisitos actuales

- Python y `venv`; entorno validado: **Linux, Python 3.14.4**. No se afirma validación multiplataforma.
- Rangos en `re-loyal/requirements.txt`; versiones exactas validadas en `re-loyal/requirements.lock` (incluye los extras originales; no es un lock con hashes ni una matriz de plataformas).
- Permiso de escritura en el directorio de datos configurado.
- Para Google real: cuenta emisora, API y cuenta de servicio autorizadas, JSON privado y recursos gráficos públicamente accesibles por HTTPS.
- La cámara del navegador requiere HTTPS o localhost. El equipo móvil no interpreta el localhost de la computadora como el suyo.

## Instalación

Desde la raíz del repositorio:

```bash
cd re-loyal
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.lock
```

En Windows, activa con `.venv\Scripts\Activate.ps1` en lugar de `source`.

**Solo si no existe `.env`**, crea una configuración nueva a partir de `.env.example`. No sobrescribas una configuración o credencial existente:

```bash
cp .env.example .env
```

No se necesita copiar, renombrar ni regenerar un JSON de servicio válido. Configura su ruta real. Las variables exportadas por la terminal prevalecen sobre `.env`; `Config` usa `load_dotenv` sin sobrescribirlas.

### Configuración

| Variable | Responsabilidad actual |
|---|---|
| `APP_ENV` | `development` por defecto; `test` para inyección explícita de fixtures; `production` con validaciones estrictas. Desarrollo y producción usan Google REAL. |
| `GOOGLE_WALLET_MODE` | Legado: ignorado por el producto en desarrollo/producción, con aviso en consola. Solo fixtures test conservan demo/real por compatibilidad. No equivale al Demo Mode del emisor Google. |
| `GOOGLE_WALLET_ISSUER_ID` | Emisor; no cambiar sin plan para los objetos ya emitidos. |
| `GOOGLE_WALLET_SERVICE_ACCOUNT_FILE` | JSON privado, fuera de recursos públicos y Git. |
| `GOOGLE_WALLET_CLASS_SUFFIX` | Prefijo para clases nuevas; los IDs existentes se conservan en DB. |
| `GOOGLE_WALLET_LOGO_URL` | Logo inicial para el seed y adaptador histórico. El programa activo guarda su propio logo. |
| `GOOGLE_WALLET_ORIGINS` | Orígenes utilizados en la firma del enlace de guardado. |
| `SECRET_KEY` | Estable y privada. Sin ella en desarrollo, se crea `session.key` junto a la DB con permiso 0600; se reutiliza. Producción exige clave explícita de al menos 32 caracteres. |
| `PLATFORM_DATABASE` | Base activa. Por defecto `instance/platform.sqlite3`, relativa a `re-loyal/`. |
| `PUBLIC_BASE_URL` | Origen público de enlaces. También afecta a hosts confiables y cookie HTTPS. |
| `PUBLIC_ASSET_BASE_URL` | Origen HTTPS que **debe servir realmente** `/media` y `/art`. Configurarlo no sube ni publica archivos automáticamente. |
| `PORT` | Puerto local, 5000 por defecto. |
| `LOYALTY_TEST_TOOLS` | Herramientas explícitas de movimientos de prueba. No usar con clientes reales. |
| `GOOGLE_WALLET_STAMP_*_URL` | Compatibilidad histórica; no son controles del editor activo. |

No debes alternar modos internos: configura una vez emisor, credencial y recursos autorizados de desarrollo. Esto **no modifica** el Demo Mode oficial del emisor ni elimina restricciones Google. Las simulaciones pertenecen a tests explícitos. No cambies IDs/emisor de tarjetas existentes para resolver un error de configuración.

### Base de datos y cuentas

Esquema vigente: **v4**. La fábrica Flask/WSGI no migra bases operativas. El comando oficial de desarrollo migra bajo lock **antes de iniciar web/worker**, con backup SQLite consistente y verificado antes de cada cambio de versión. Una migración fallida revierte su versión; las versiones previas ya completadas permanecen. Los backups `*.pre-vN.sqlite3` se guardan junto a la DB; nunca se sobrescriben.

Antes del primer arranque actualizado, **detén tú mismo el servidor anterior desde su terminal**, especialmente si es anterior al mecanismo de locks. No ejecutes migraciones mientras otra instalación usa la DB. Si prefieres separar el mantenimiento: `python app.py --migrate` migra sin red y sin iniciar servicios. Conserva además un backup privado de configuración, DB y uploads; un backup de DB no respalda imágenes.

`instance/demo-mobile.sqlite3` es una base histórica distinta; no es la base de la plataforma actual. No se fusiona ni elimina automáticamente.

En una instalación nueva de **pruebas con datos ficticios**, el comando explícito `python app.py --seed-demo` crea las cuentas descritas en `re-loyal/README.md` —desde aquí, [README de la aplicación](re-loyal/README.md)—. Rechaza sobrescribir cuentas existentes. **No es un mecanismo de alta segura para producción**; el bootstrap de administrador no demo es una tarea pendiente de consolidación.

## Único arranque web oficial actual

Desde `re-loyal/`, con el entorno virtual activado:

```bash
python app.py
```

Acceso habitual: **http://127.0.0.1:5000/login**. La consola identifica build, PID web/worker, entorno, ruta de DB y configuración local Wallet (no promete autorización OAuth). Mantén la terminal abierta: **Ctrl+C** o SIGTERM cierran web y worker; los trabajos permanecen. Si el worker falla, se detiene también la web con error en vez de aparentar que todo funciona. No hay recarga automática.

El footer, la cabecera `X-RELOYAL-Build` y `/healthz` identifican el mismo build. CSS/JS incluyen ese identificador en su URL. `/healthz` muestra versión de esquema, heartbeat del worker y contadores de trabajos, nunca credenciales ni rutas privadas. `status=ok` indica respuesta web, no recepción de notificaciones ni autorización Google; comprueba también `worker=active`.

No ejecutes simultáneamente otra copia con `flask run` o desde otro directorio. Si el puerto está ocupado, identifica y detén desde tu terminal el proceso anterior; no arranques otra versión inadvertidamente. No se configura el servidor en segundo plano.

`--port` es un override temporal del mismo punto de entrada, no otra implementación. Las rutas oficiales son `/login`, `/admin/`, `/business/...` y `/p/<slug>...`.

### Procesamiento durable y comandos auxiliares

- SQLite está embebido; no requiere otro servidor de base de datos.
- El mismo comando inicia un único worker como hijo supervisado. No requiere Redis, otra aplicación ni otro servidor de datos.
- Publicación, alta, movimientos, ciclos, perfil, baja y confirmación de mensajes registran trabajos en la misma transacción que sus cambios. Las rutas normales no llaman a Google ni crean hilos de campañas. La firma local del enlace sigue disponible en HTTP.
- Jobs con claim atómico, leases recuperables, backoff y máximo de ocho fallos de procesamiento. Un error Wallet no deshace un movimiento confirmado. Las sincronizaciones proyectan el estado vigente, no snapshots antiguos. Un envío incierto solo se comprueba por GET: nunca se repite automáticamente su POST.
- **No se adoptan todos los pendientes históricos al arrancar.** Solo se procesan jobs registrados. Los nuevos trabajos pendientes sí se recuperan tras reiniciar, después de su lease (hasta 15 minutos si hubo cierre forzado).

```bash
python app.py --check-config
```

Validación local, sin iniciar servicios, crear DB ni llamar a Google. La carga de una clave RSA no prueba permisos externos.

```bash
python app.py --check-wallet
```

Diagnóstico remoto de solo lectura: carga credenciales, OAuth y consulta de clases; no prueba apariencia ni recepción de push.

```bash
python app.py --sync-wallet
```

**Adopción histórica explícita:** registra hasta 25 tarjetas/bajas/destinatarios pendientes que no tienen un trabajo activo. No llama a Google en ese comando, pero **el siguiente arranque los procesará con efectos reales**. Requiere web/worker detenidos y autorización sobre esos recursos. No es una prueba inocua. Los mensajes inciertos adoptados se reconcilian, no se repostean. Ajustes permite solicitar de nuevo sincronizaciones/bajas del local; no constituye adopción automática de campañas históricas.

`--loyalty-tests` habilita movimientos de prueba explícitos y actualiza el pase real correspondiente: usa solo clientes autorizados de desarrollo. Los flags LAN históricos se conservan por compatibilidad de pruebas, pero el CLI normal de desarrollo REAL rechaza `--lan-test`; no constituyen una segunda app DEMO. El acceso móvil HTTPS unificado y hosting de imágenes siguen pendientes; no se publica ningún túnel automáticamente.

## Pruebas

Desde `re-loyal/`:

```bash
python -B -m pytest -q -p no:cacheprovider -m 'not integration'
python -m pip check
git diff --check
```

Las pruebas de plataforma usan DB temporales y un transporte Google de contrato, sin recibir notificaciones físicas ni consumir cuotas reales de Google. No constituyen una segunda aplicación de producción.

El PNG existente `re-loyal/static/images/RL.png` es canónico y está fijado por SHA-256 sin modificar su contenido. Resultados y evidencia de regresión: [informe de etapas 0–2](re-loyal/docs/consolidacion-etapas-0-2.md).

La prueba `integration` existente es histórica: llama a `GoogleWallet.prepare()`, crea recursos reales y no implementa limpieza. **No valida por sí sola el recorrido vigente de alta/publicación/sellos/mensajes.** No se ejecuta como parte de este procedimiento normal. El plan incluye una nueva prueba real del flujo canónico con emisor/datos de desarrollo y autorización explícita.

## Producción: todavía pendiente

`python app.py` usa Werkzeug de desarrollo y rechaza `APP_ENV=production`. **No se debe publicar directamente como despliegue comercial.** Se conserva la fábrica WSGI `app:create_app()`; el futuro despliegue debe ejecutar migraciones antes de servir y supervisar además `python app.py --worker` (foreground, DB ya migrada, singleton). No lances este worker adicional junto al arranque oficial de desarrollo. Producción exige SECRET_KEY explícita, PUBLIC_BASE_URL HTTPS y herramientas de pruebas desactivadas.

Continúan pendientes el despliegue WSGI/TLS, bootstrap seguro de administrador, publicación real de imágenes, pruebas de carga, monitorización operativa, política de retención y validación en dispositivo. No se incorporan nuevos proveedores ni se implementan las etapas de editor, diseño o PWA todavía.

## Documentación

- [Diagnóstico integral, inventario y plan de consolidación](re-loyal/docs/auditoria-consolidacion.md).
- [Resultados y comprobación personal de etapas 0–2](re-loyal/docs/consolidacion-etapas-0-2.md).
- [Decisiones arquitectónicas](re-loyal/docs/adr/).
- [Referencia Wallet proporcionada](documentacion/Google-Wallet.md).
- [Referencia de diseño web proporcionada](documentacion/Diseno-Web.md).
- [Detalle de recorridos actuales](re-loyal/README.md).
- [Mapa actual de pantallas](re-loyal/docs/ui-map.md).

Los documentos de etapas anteriores en `re-loyal/docs/` contienen decisiones superadas; la auditoría identifica sus contradicciones. No uses informes históricos como instrucciones alternativas de ejecución.
