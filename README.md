# RE-LOYAL

Una aplicación web de fidelización para administrador, negocios y clientes, con Flask/Jinja, SQLite y Google Wallet Loyalty Cards.

## Estado y referencia oficial

**El proyecto está en fase de consolidación; no está certificado para producción.** La aplicación vigente se encuentra en `re-loyal/`. Este README es el punto de entrada del repositorio. La [auditoría de consolidación](re-loyal/docs/auditoria-consolidacion.md) distingue funcionamiento actual, código histórico y cambios propuestos pendientes de aprobación.

La biblioteca `documentacion/` es referencia técnica, **no una aplicación ejecutable**. Contiene síntesis y extractos; las propiedades externas se contrastan con la documentación oficial y el esquema REST vigente.

```text
re-loyal/app.py → web/platform.py → rutas de autenticación, admin, negocio y cliente
                                 → servicios → repositorio SQLite
                                 → WalletSync / WalletCampaigns → Google Wallet
```

No existe un frontend móvil separado. `templates/platform/` y `static/{css,js}/platform.*` son la interfaz activa. El adaptador histórico `GoogleWallet.prepare()` no es el flujo de emisión de la aplicación actual.

## Requisitos actuales

- Python 3 y `venv`; el entorno auditado usa **Python 3.14.4**. Todavía no existe una matriz de versiones oficialmente fijada ni lockfile reproducible.
- Dependencias en `re-loyal/requirements.txt`.
- Permiso de escritura en el directorio de datos configurado.
- Para Google real: cuenta emisora, API y cuenta de servicio autorizadas, JSON privado y recursos gráficos públicamente accesibles por HTTPS.
- La cámara del navegador requiere HTTPS o localhost. El equipo móvil no interpreta el localhost de la computadora como el suyo.

## Instalación

Desde la raíz del repositorio:

```bash
cd re-loyal
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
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
| `GOOGLE_WALLET_MODE` | `real` llama a Google; `demo` bloquea emisión/sincronización/envío, pero conserva las operaciones locales y la vista previa. No es el Demo Mode del emisor Google. |
| `GOOGLE_WALLET_ISSUER_ID` | Emisor; no cambiar sin plan para los objetos ya emitidos. |
| `GOOGLE_WALLET_SERVICE_ACCOUNT_FILE` | JSON privado, fuera de recursos públicos y Git. |
| `GOOGLE_WALLET_CLASS_SUFFIX` | Prefijo para clases nuevas; los IDs existentes se conservan en DB. |
| `GOOGLE_WALLET_LOGO_URL` | Logo inicial para el seed y adaptador histórico. El programa activo guarda su propio logo. |
| `GOOGLE_WALLET_ORIGINS` | Orígenes utilizados en la firma del enlace de guardado. |
| `SECRET_KEY` | Clave de sesión estable y privada. Actualmente, si falta, cambia en cada proceso: no es adecuado para producción ni múltiples procesos. |
| `PLATFORM_DATABASE` | Base activa. Por defecto `instance/platform.sqlite3`, relativa a `re-loyal/`. |
| `PUBLIC_BASE_URL` | Origen público de enlaces. También afecta a hosts confiables y cookie HTTPS. |
| `PUBLIC_ASSET_BASE_URL` | Origen HTTPS que **debe servir realmente** `/media` y `/art`. Configurarlo no sube ni publica archivos automáticamente. |
| `PORT` | Puerto local, 5000 por defecto. |
| `LOYALTY_TEST_TOOLS` | Herramientas explícitas de movimientos de prueba. No usar con clientes reales. |
| `GOOGLE_WALLET_STAMP_*_URL` | Compatibilidad histórica; no son controles del editor activo. |

Para trabajar habitualmente contra Google real, configura `GOOGLE_WALLET_MODE=real` una vez en tu `.env` de desarrollo. No es necesario anteponerlo en cada comando. Esto **no modifica** el modo oficial de la cuenta emisora ni elimina cuotas Google. Usa datos y recursos dedicados al desarrollo.

### Base de datos y cuentas

La fábrica actual crea/migra la base al inicializarse. Esquema vigente: **v3**. Antes de actualizar una instalación, detén procesos y realiza una copia SQLite consistente y verificable. El mecanismo actual de migración se debe separar del arranque antes de producción.

`instance/demo-mobile.sqlite3` es una base histórica distinta; no es la base de la plataforma actual. No se fusiona ni elimina automáticamente.

En una instalación nueva de **pruebas con datos ficticios**, el comando explícito `python app.py --seed-demo` crea las cuentas descritas en `re-loyal/README.md` —desde aquí, [README de la aplicación](re-loyal/README.md)—. Rechaza sobrescribir cuentas existentes. **No es un mecanismo de alta segura para producción**; el bootstrap de administrador no demo es una tarea pendiente de consolidación.

## Único arranque web oficial actual

Desde `re-loyal/`, con el entorno virtual activado:

```bash
python app.py
```

Acceso: **http://127.0.0.1:5000/login**. El modo se obtiene de la configuración. Mantén esa terminal abierta; **Ctrl+C** detiene el servidor. Si cambias código o configuración, detén y ejecuta de nuevo el mismo comando; el servidor actual no tiene recarga automática.

No ejecutes simultáneamente otra copia con `flask run` o desde otro directorio. Si el puerto está ocupado, identifica y detén desde tu terminal el proceso anterior; no arranques otra versión inadvertidamente. No se configura el servidor en segundo plano.

`--port` es un override temporal del mismo punto de entrada, no otra implementación. Las rutas oficiales son `/login`, `/admin/`, `/business/...` y `/p/<slug>...`.

### Procesamiento actual y comandos auxiliares

- SQLite está embebido; no requiere otro servidor de base de datos.
- No hay un worker supervisado ni scheduler permanente. Las operaciones intentan sincronizar Google después del commit local.
- Las campañas confirmadas usan un hilo de fondo del proceso web; los pendientes quedan en DB, pero el hilo no sobrevive al cierre. Un resultado incierto se comprueba sin repostearlo a ciegas.

```bash
python app.py --check-wallet
```

Diagnóstico remoto de solo lectura: carga credenciales, OAuth y consulta de clases; no prueba apariencia ni recepción de push.

```bash
python app.py --sync-wallet
```

**Comando con efectos externos en REAL:** procesa pendientes y bajas según el código actual; no es un demonio y no debe ejecutarse contra recursos de clientes para una prueba inocua.

`--loyalty-tests` habilita movimientos de prueba explícitos; con REAL actualiza el pase real correspondiente. `--lan-test` y `--lan-business` son herramientas locales históricas que actualmente exigen DEMO. Esa limitación es interna, no una exigencia de Google. La propuesta de entornos HTTPS unificados está en la auditoría; no se ha implementado aún.

## Pruebas

Desde `re-loyal/`:

```bash
python -B -m pytest -q -p no:cacheprovider -m 'not integration'
python -m pip check
git diff --check
```

Las pruebas de plataforma usan DB temporales y un transporte Google de contrato, sin recibir notificaciones físicas ni consumir cuotas reales de Google. No constituyen una segunda aplicación de producción.

Última ejecución de auditoría: **188 correctas, 1 fallo por ausencia de `RL.png` en la raíz y 1 integración excluida**. El recurso servido existe en `re-loyal/static/images/RL.png`; el origen gráfico canónico debe resolverse sin inventar ni sustituir la marca.

La prueba `integration` existente es histórica: llama a `GoogleWallet.prepare()`, crea recursos reales y no implementa limpieza. **No valida por sí sola el recorrido vigente de alta/publicación/sellos/mensajes.** No se ejecuta como parte de este procedimiento normal. El plan incluye una nueva prueba real del flujo canónico con emisor/datos de desarrollo y autorización explícita.

## Producción: todavía pendiente

`python app.py` usa el servidor Flask de desarrollo. **No se debe publicar directamente como despliegue comercial.** La producción requiere WSGI y HTTPS, configuración validada, clave estable, migraciones controladas, worker supervisado, copias/restauración probadas, almacenamiento público de imágenes, observabilidad y separación de recursos por entorno.

La arquitectura propuesta conserva la misma fábrica y servicios. No se creará una aplicación funcional distinta para producción. Los comandos y archivos de despliegue definitivos se implementarán después de aprobar la consolidación, no se presentan aquí como disponibles.

## Documentación

- [Diagnóstico integral, inventario y plan de consolidación](re-loyal/docs/auditoria-consolidacion.md).
- [Referencia Wallet proporcionada](documentacion/Google-Wallet.md).
- [Referencia de diseño web proporcionada](documentacion/Diseno-Web.md).
- [Detalle de recorridos actuales](re-loyal/README.md).
- [Mapa actual de pantallas](re-loyal/docs/ui-map.md).

Los documentos de etapas anteriores en `re-loyal/docs/` contienen decisiones superadas; la auditoría identifica sus contradicciones. No uses informes históricos como instrucciones alternativas de ejecución.
