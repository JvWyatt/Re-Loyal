# RE-LOYAL

Fidelización digital para pequeños comercios. El comercio registra a sus clientes, cada cliente guarda su tarjeta (Google Wallet, Apple Wallet o web) con un QR único y, en cada visita, el comercio escanea el QR para darle un sello.

Los clientes **no crean cuenta**: dejan nombre, teléfono, correo (opcional) y fecha de nacimiento.

## Qué incluye la versión 1

| Apartado | Función |
|---|---|
| **Inicio** | Clientes, nuevos, sellos de la semana, tarjetas activas, recompensas por entregar y gráfica de sellos por día |
| **Escanear** | Cámara del teléfono → tarjeta del cliente → un toque para el sello o la recompensa |
| **Clientes** | Buscar, registrar en el mostrador, editar, eliminar |
| **Tarjeta** | Editor visual completo con vista previa de Google y Apple, vigencia opcional y **Nuevo programa** (renueva premio, promoción, sellos y vigencia reiniciando los sellos) |
| **Mensajes** | Segmentos (cumpleaños, cerca de completar, nuevos, todos) o mensaje individual, enviados como **mensajes nativos de Google Wallet con notificación** (`AddMessage` + `TEXT_AND_NOTIFY`), con historial, límites y reintentos |
| **Negocio** | Enlace y QR del programa, estado de Google Wallet |

Pendiente para próximas versiones: mensajes por WhatsApp/SMS (los de Google Wallet ya funcionan), emisión de `.pkpass` firmado de Apple (requiere licencia de Apple), verificación por SMS. Arquitectura y decisiones: [re-loyal/docs/arquitectura.md](re-loyal/docs/arquitectura.md).

## Instalación

Requisitos: Linux/macOS, Python 3.12 o superior (validado con 3.14).

```bash
cd re-loyal
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.lock      # o requirements.txt
cp .env.example .env                            # solo si aún no existe; edítalo
```

`.env` nunca se sube a Git. Variables en [re-loyal/.env.example](re-loyal/.env.example). Sin credenciales de Google, la aplicación funciona (modo local) pero no emite tarjetas de Google Wallet.

## Base de datos

SQLite en `re-loyal/instance/platform.sqlite3` (configurable con `PLATFORM_DATABASE`).

```bash
python app.py --migrate           # crea o actualiza el esquema (hace copia antes de cada versión)
python app.py --restore-demo      # opcional: Gol Dorado con ~10 clientes de muestra
python app.py --create-admin tu@correo.com   # servidor nuevo: primer administrador de plataforma
```

El arranque normal también migra. Detalles de la demostración: [re-loyal/docs/demo.md](re-loyal/docs/demo.md).

## Ejecutar

```bash
python app.py                      # http://127.0.0.1:5000  (web + worker de Google Wallet)
python app.py --port 5050          # otro puerto sin editar .env
python app.py --check-config       # valida la configuración, sin red
python app.py --check-wallet       # prueba las credenciales de Google (solo lectura)
```

- Comercio: `/login` → `/business/`. Administrador de plataforma: `/login` → `/admin/` (crea y activa comercios).
- Clientes: `/p/<slug-del-comercio>` (el QR del programa apunta ahí).
- La cámara del navegador exige HTTPS o `localhost`. Para probar desde un teléfono necesitas un dominio HTTPS ([re-loyal/docs/despliegue.md](re-loyal/docs/despliegue.md)).

## Pruebas

```bash
python -B -m pytest -q -m 'not integration'
```

Las pruebas no llaman a Google. Las marcadas `integration` son opcionales y pueden crear recursos reales.

## Google Wallet y Apple Wallet

- **Google:** `GOOGLE_WALLET_ISSUER_ID`, el JSON de la cuenta de servicio en `re-loyal/credentials/` (fuera de Git) y un logo HTTPS. Cada comercio tiene su clase; los cambios llegan a las tarjetas ya emitidas.
- **Apple:** el creador y la vista previa del editor funcionan sin licencia. Para emitir el `.pkpass` hará falta Pass Type ID, Team ID y certificados (`APPLE_*` en `.env.example`). El sistema principal no depende de ello.
- Referencias técnicas: [documentacion/](documentacion/) y [re-loyal/docs/wallet-auditoria.md](re-loyal/docs/wallet-auditoria.md).

## Seguridad y datos

- Cada comercio solo ve sus clientes, tarjetas, programa y mensajes (claves compuestas y filtro en cada ruta).
- El QR contiene un identificador aleatorio, sin datos personales.
- Secretos fuera de Git: `.env`, `credentials/`, `instance/` (base, imágenes, clave de sesión) están en `.gitignore`.
- Producción: HTTPS, `SECRET_KEY` propia de 32+ caracteres y `/admin/` accesible solo desde `127.0.0.1` ([despliegue](re-loyal/docs/despliegue.md)). `--restore-demo` está bloqueado en producción.

## Licencia y créditos

Iconos de sellos bajo la licencia incluida en `re-loyal/static/vendor/sellos/`; lector QR [ZXing](re-loyal/static/vendor/zxing/LICENSE).
