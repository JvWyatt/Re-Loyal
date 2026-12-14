# Servidor de pruebas con HTTPS

La computadora sigue siendo desarrollo; el servidor es el entorno de pruebas con su **propia base
y su propio sufijo de clase de Google** (`reloyal-servidor`). No copies tu base local al servidor:
las dos copias apuntarían a los mismos pases de Google y borrar un cliente en una expira su pase en la otra.

## Qué necesita la aplicación
Un solo servidor Linux pequeño (1 vCPU, 1 GB basta), disco persistente (SQLite e imágenes en
`/var/lib/reloyal`), dos procesos (web con gunicorn y worker de Wallet), HTTPS y un dominio. No hace
falta base de datos aparte, almacenamiento de objetos, CDN ni contenedores.

## Proveedor
| Opción | Coste | A favor | En contra |
|---|---|---|---|
| **Oracle Cloud Always Free** (recomendada) | 0 | Ampere A1 hasta 2 OCPU/12 GB (reducido en junio de 2026) o 2 micro AMD | Pide tarjeta para verificar; a veces «sin capacidad»; puede recuperar máquinas inactivas |
| VPS de pago (p. ej. Hetzner CAX11) | ~6,5 €/mes | Estable y simple | Cuesta; disponibilidad variable a finales de 2026 |

No sirven los planes gratuitos con disco efímero (la base se perdería en cada reinicio).

## Paso 0 · Antes de empezar
1. El código debe estar en GitHub (el servidor lo clona de ahí).
2. Ten a mano tu **Issuer ID** y el archivo JSON de la cuenta de servicio (`re-loyal/credentials/`).
3. Crea una clave SSH en tu computadora si no tienes: `ssh-keygen -t ed25519` (Enter a todo) y
   copia la salida de `cat ~/.ssh/id_ed25519.pub`.

## Paso 1 · Cuenta Oracle
En https://www.oracle.com/cloud/free/ → *Start for free*. **Home region**: la más cercana a tus clientes
(no se puede cambiar). Deja la cuenta en *Always Free* (no la pases a *Pay As You Go* sin entender que puede cobrar).

## Paso 2 · Crear la máquina
Menú → *Compute* → *Instances* → *Create instance*:
- Name: `reloyal`
- Image: **Canonical Ubuntu 26.04** (si no aparece, 24.04)
- Shape: *Ampere* → `VM.Standard.A1.Flex`, **1 OCPU, 6 GB**. Si dice *out of capacity*: `VM.Standard.E2.1.Micro`.
  Ambas deben mostrar la etiqueta *Always Free-eligible*.
- Networking: crear VCN nueva y **Assign a public IPv4 address: sí**
- SSH keys: *Paste public keys* → pega tu clave pública
- Anota la **IP pública**.

## Paso 3 · Abrir los puertos 80 y 443
Consola: instancia → subred → *Security List* → *Add Ingress Rules*: origen `0.0.0.0/0`, TCP, puerto `80`; repite con `443`.
Dentro del servidor (las imágenes de Oracle traen su propio cortafuegos):
```bash
ssh ubuntu@IP_PUBLICA
sudo iptables -I INPUT 6 -m state --state NEW -p tcp --dport 80 -j ACCEPT
sudo iptables -I INPUT 6 -m state --state NEW -p tcp --dport 443 -j ACCEPT
sudo netfilter-persistent save
```

## Paso 4 · Subdominio gratis
En https://www.duckdns.org entra con GitHub o Google, crea un subdominio (ej. `golreloyal`) y pon la IP pública en *current ip*.

## Paso 5 · Instalar
En el servidor:
```bash
sudo git clone https://github.com/JvWyatt/Re-Loyal.git /opt/reloyal
sudo bash /opt/reloyal/re-loyal/deploy/instalar.sh golreloyal.duckdns.org
```

## Paso 6 · Credenciales (nunca al repositorio)
En **tu computadora**, desde `re-loyal/`:
```bash
scp credentials/TU-ARCHIVO.json ubuntu@IP_PUBLICA:/tmp/gw.json
```
En el servidor:
```bash
sudo mv /tmp/gw.json /etc/reloyal/google-wallet.json
sudo nano /etc/reloyal/env        # cambia TU_ISSUER_ID; Ctrl+O, Enter, Ctrl+X
sudo bash /opt/reloyal/re-loyal/deploy/arrancar.sh
sudo bash /opt/reloyal/re-loyal/deploy/admin.sh --check-wallet
sudo bash /opt/reloyal/re-loyal/deploy/admin.sh --create-admin TU_CORREO
```

## Paso 7 · Primer uso
`https://golreloyal.duckdns.org/login` → administrador → **Negocios → Crear un local** → *Gestionar local* →
**Programas**: sube logo, deja **Sellos gráficos activado**, elige cartilla o barra → **Guardar y publicar**.
Después registra tu teléfono en `/p/<dirección-del-local>` y pulsa *Agregar a Google Wallet*.

Mientras tu emisor de Google esté en modo demostración, solo las **cuentas de prueba** que añadas en
Google Pay & Wallet Console pueden guardar pases, y verán «[SOLO PARA PRUEBAS]». Es una restricción de
Google; se quita al solicitar *publishing access*.

## Publicar cambios
En tu computadora: commit y push. En el servidor:
```bash
sudo bash /opt/reloyal/re-loyal/deploy/actualizar.sh
```
Hace copia de la base en `/var/lib/reloyal/copias/`, actualiza y reinicia. Copia diaria (opcional):
`sudo crontab -e` y añade
`0 4 * * * sudo -u reloyal sqlite3 /var/lib/reloyal/platform.sqlite3 ".backup '/var/lib/reloyal/copias/diaria.sqlite3'"`

## Si algo falla
```bash
sudo journalctl -u reloyal-web -n 50 --no-pager
sudo journalctl -u reloyal-worker -n 50 --no-pager
sudo journalctl -u caddy -n 50 --no-pager
```

## Apple Wallet
Requiere Apple Developer Program (99 USD/año), un Pass Type ID, su certificado y el WWDR. El diseño y el
`pass.json` están listos; falta implementar la firma (`services/apple_wallet.py: build_pkpass`). No es parte de este despliegue.
