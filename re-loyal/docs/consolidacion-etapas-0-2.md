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
