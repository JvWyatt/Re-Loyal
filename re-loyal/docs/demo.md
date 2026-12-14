# Entorno de demostración

Comercio de ejemplo: **Gol Dorado** (alquiler de canchas sintéticas), con 10 clientes de muestra.

```bash
cd re-loyal
python app.py --restore-demo        # con los servicios detenidos
python app.py                       # http://127.0.0.1:5000
```

## Qué hace `--restore-demo`

1. Hace una copia consistente de la base actual en `instance/copias/platform-antes-de-demo-AAAAMMDD-HHMMSS.sqlite3`.
2. Construye una base nueva. Si la anterior tenía cuentas, **copia tal cual** las cuentas del administrador de plataforma y del dueño de Gol Dorado (mismo ID, correo y hash de contraseña), el comercio, su programa publicado e imágenes. No se regenera ni cambia ninguna credencial.
3. Conserva los clientes reales con tarjeta en Google Wallet (con su historial).
4. Añade 9 clientes ficticios con cumpleaños próximos, sellos repartidos en los últimos días y una tarjeta lista para canjear. Quedan marcados `test_batch='demo'`: **nunca se envían a Google Wallet**.
5. Verifica la integridad y reemplaza la base. Es repetible: no duplica clientes.

En una instalación nueva (sin base), crea las cuentas de demostración:

| Cuenta | Correo | Acceso |
|---|---|---|
| Administrador de plataforma | `admin@reloyal.test` | `/admin/` |
| Dueño de Gol Dorado | `gol@reloyal.test` | `/business/` |

Las contraseñas de estas cuentas nuevas están en `services/demo.py` (`DEMO_ACCOUNTS`). Son solo para demostración: el comando se niega a ejecutarse con `APP_ENV=production`. En un servidor real crea tu administrador con `python app.py --create-admin tu@correo.com` y el comercio desde `/admin/`.

## Recuperar la base anterior

```bash
cp instance/copias/platform-antes-de-demo-AAAAMMDD-HHMMSS.sqlite3 instance/platform.sqlite3
python app.py --migrate
```
