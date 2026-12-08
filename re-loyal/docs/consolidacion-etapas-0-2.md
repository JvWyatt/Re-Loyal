# Consolidación — resultados de etapas 0–2

## Etapa 0 — completada

- Baseline anterior protegido en commit local `b6de9ac`, sin push.
- Backup privado: `instance/backups/pre-consolidation-20261207T225318Z/`; fuente,
  bundle Git, configuración y credencial, imágenes y backups SQLite consistentes.
- No se inició/detuvo el servidor del usuario (puerto 5000) ni se modificó su DB.
- Se registró la dirección aprobada en ADR 0001.
- Se consolidó la referencia gráfica en el PNG existente y se fijó su SHA-256,
  sin reconstruir el original raíz ausente ni modificar el recurso servido.
- Pruebas: **189 correctas, 1 integración real excluida** (100,42 s).

Las etapas posteriores se documentarán aquí con resultados comprobados.

## Etapa 1 — ejecución y entornos

- Development utiliza Google REAL con configuración local validada; APP_ENV test
  conserva fixtures explícitas, no una segunda aplicación del producto.
- El `.env` existente no se sobrescribe. El modo legado se identifica en consola.
- Clave de sesión privada persistente en desarrollo; producción exige clave explícita.
- Hash de build en consola, cabecera HTTP, /healthz, footer y URLs CSS/JS.
- Lock por base y comprobación de puerto, sin detener procesos ajenos.
- Diagnóstico --check-config sin red ni DB y --check-wallet remoto solo si se solicita.
- Primera regresión completa: **197 correctas, 1 integración excluida** (97,98 s).
- No se han iniciado servicios en los puertos del usuario ni modificado su DB.
