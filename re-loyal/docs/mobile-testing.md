# Prueba local y móvil

**Actualización:** para gestionar un negocio desde el teléfono usa `python app.py --lan-test --lan-business`. El acceso sigue autenticado y solo en Wi-Fi privada/DEMO; el administrador general permanece en la computadora. La cámara en vivo exige HTTPS/localhost. En HTTP hay lectura de foto con ZXing local y código manual. No confundir disponibilidad del código con prueba óptica en dispositivo; [instrucciones actuales](../README.md).

1. `python app.py --seed-demo` una vez. Inicia con `python app.py --lan-test`.
2. En computadora: `http://127.0.0.1:5000/login`, cuenta Gol Dorado del README.
3. Guarda/publica desde Mi programa. Abre QR y NFC; el enlace debe contener la IP Wi-Fi, no localhost.
4. Teléfono en la misma Wi-Fi: escanea QR o abre `http://IP:5000/p/gol-dorado`.
5. Usa datos ficticios. Guarda el código privado. Muestra el QR individual al negocio, identifica esa tarjeta en Gestión de sellos y otorga uno. Recarga el teléfono: 1/7.
6. Prueba recuperación desde navegador privado con teléfono + código. Sin código no se concede acceso. Prueba duplicado, un segundo sello el mismo día y canje prematuro: deben rechazarse sin alterar el historial.
7. Admin/negocio no están disponibles desde el teléfono en modo LAN. HTTP no cifra datos. La cámara en HTTP LAN depende del navegador; usa el ID manual. NFC simple abre la misma URL del QR.

`--lan-ip 192.168.x.x --port 5050` selecciona interfaz/puerto. No deshabilites el firewall ni publiques el servidor de desarrollo. Ctrl+C detiene el proceso.

Para Wallet, detén LAN y ejecuta en computadora `GOOGLE_WALLET_MODE=real python app.py`. El mismo registro público prepara el pase automáticamente. Requiere credenciales/roles y logo HTTPS. No uses REAL en `--lan-test`. Banner compuesto/imagenes subidas solo disponibles a Google con hosting HTTPS configurado; no se crea un túnel automáticamente.

Emitir/actualizar por API fue comprobado. Guardar y ver el pase en el teléfono requiere Google Wallet, cuenta autorizada y acción del usuario: todavía no se ha confirmado. Consulta el estado `hasUsers` mediante «Actualizar / reintentar Wallet» después de guardarlo.
