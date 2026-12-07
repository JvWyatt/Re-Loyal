# ADR 0001 — Monolito modular y alcance aprobado

Estado: aceptado por el propietario el 7 de diciembre de 2026.

Una aplicación Flask/Jinja, SQLite mientras sea adecuado, dominio independiente
de proveedores y un único contrato futuro de diseño/proyección Wallet. Mantener
teléfono obligatorio. Google Wallet es prioritario; no añadir Apple ni proveedores
de correo, SMS, RCS o WhatsApp en estas etapas.

Se autorizan etapas 0 (baseline), 1 (ejecución/entornos) y 2 (persistencia/trabajos
durables). Editor, assets, retención de un mensaje propio y rediseño Mobile First
están aprobados como dirección, no para implementar antes de validar estas etapas.

Desarrollo utiliza Google real configurado; los dobles de transporte pertenecen a
tests explícitos. Entorno interno no equivale al Demo Mode del emisor Google.
Preservar IDs, QR, ledger, reglas de fidelización y criterio de destinatario Wallet:
solo pase guardado. No confundir aceptación con recepción push.

El operador controla su terminal. El agente no arranca ni detiene su servidor
habitual, no hace push, no despliega y no ejecuta operaciones masivas Google.
Pruebas aisladas con recursos temporales/dobles no son un despliegue del producto.

## Protección del baseline

- Commit local `b6de9ac`: estado anterior a consolidación, incluido trabajo que
  antes estaba sin registrar; no se hizo push.
- Backup privado en `instance/backups/pre-consolidation-20261207T225318Z/`, ignorado
  por Git: fuente, bundle Git, configuración/credencial con 0600, bases copiadas con
  SQLite Backup API e imágenes subidas. Manifiesto de hashes privado.
- Ninguna migración operativa se ejecuta sobre la DB que usa el servidor activo
  durante la implementación; se ensaya sobre copias.
- El logo servido se fija por hash como recurso canónico; no se recrea el archivo
  raíz ausente ni se debilita la comprobación de identidad gráfica.

Antes de retirar compatibilidad, trasladar su cobertura y verificar referencias.
No hay obligación de eliminar el adaptador histórico en las etapas 0–2.
