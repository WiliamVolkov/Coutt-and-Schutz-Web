# Coutt & Schutz Web

## Funciones
- Catálogo separado en dos secciones: vehículos usados e importaciones a pedido.
- Las imágenes se leen desde las publicaciones originales de Discord.
- Las importaciones se muestran como encargos: el importe es el costo de importación, no un precio de stock disponible.
- Inicio de sesión mediante Discord OAuth2.
- Contacto web que crea un canal privado en la categoría de tickets configurada.
- Mensajes de la web enviados al canal de Discord y lectura del historial desde la web.
- No utiliza una base de datos externa.

## Identidad visual
No se incluye ningún logo inventado ni de terceros. El encabezado utiliza únicamente el nombre escrito de Coutt & Schutz. Para colocar el logo gráfico oficial, incorporá el archivo oficial que utiliza la concesionaria.

## Discord OAuth2 (importante)
1. Abrí https://discord.com/developers/applications y seleccioná la aplicación que corresponde al bot.
2. En **OAuth2 > Redirects**, agregá la URL exacta: `https://TU-SERVICIO.onrender.com/oauth/callback`.
3. Copiá el **Application ID** a `DISCORD_CLIENT_ID` y el **Client Secret** a `DISCORD_CLIENT_SECRET`.
4. En la web se solicitan los scopes `identify` y `guilds`. El usuario debe autorizar ambos.
5. `DISCORD_REDIRECT_URI` en Render debe ser idéntica a la URL registrada: mismo dominio, ruta y protocolo HTTPS.

La versión actual verifica la pertenencia al servidor mediante `/users/@me/guilds` con el scope `guilds`. Esto evita depender de la consulta de miembro usada en la versión inicial.

## Render
- Build command: `pip install -r requirements.txt`
- Start command: `gunicorn app:app`
- Agregá individualmente las variables de `.env.example` en Render > servicio > Environment.
- No subas `.env`, tokens ni Client Secret a GitHub.
- `COOKIE_SECURE=true` para el dominio HTTPS de Render.

## Permisos del bot
El bot debe poder ver los dos canales de vehículos y leer su historial. Para crear tickets necesita administrar canales y enviar mensajes; su rol debe tener acceso a la categoría de tickets y estar correctamente configurado en los permisos de Discord.

## Limitaciones actuales
- Se leen hasta 100 publicaciones recientes de cada canal.
- El reconocimiento de publicaciones depende del formato de mensajes/embeds/componentes utilizado en Discord; conviene validar con las publicaciones reales.
- El chat no es en vivo: hay que recargar para ver respuestas nuevas.
- Todavía no se pueden adjuntar archivos desde la web.
- Discord se utiliza como almacenamiento; no borres los canales o mensajes que deban conservarse.
- La web es independiente del bot existente y no requiere reemplazar `bot.py`.


Identidad visual: el emblema oficial está en `static/img/logo-coutt-schutz.png` y se utiliza en las cabeceras de todas las páginas.
