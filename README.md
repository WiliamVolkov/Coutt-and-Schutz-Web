# Coutt & Schutz Web — primera versión

## Incluye
- Catálogo público que lee los canales de vehículos usados e importados de Discord.
- Inicio de sesión con Discord OAuth2.
- Contacto web que crea un canal privado dentro de la categoría de tickets existente.
- Chat web que lee y envía mensajes directamente al canal de Discord.
- No usa PostgreSQL ni otra base de datos.

## Importante antes de desplegar
Esta es una primera versión funcional de la web, separada del proceso actual del bot. No modifica `bot.py`.
Los mensajes se guardan en Discord. El catálogo lee los últimos 100 mensajes por canal y reconoce embeds, texto y componentes comunes; conviene validar las publicaciones reales porque el formato Components V2 puede variar.

## Discord Developer Portal
1. Abrí tu aplicación del bot en https://discord.com/developers/applications.
2. OAuth2 > Redirects: agregá exactamente `https://TU-SERVICIO.onrender.com/oauth/callback`.
3. Copiá Client ID y Client Secret a las variables de entorno de Render.
4. En OAuth2 scopes se solicitan `identify` y `guilds.members.read`.
5. El bot debe tener permisos para administrar canales, ver canales, enviar mensajes y leer historial. Su rol debe poder gestionar la categoría de tickets.

## Render
- Crear un servicio Web Service desde el repositorio o subir estos archivos a un repositorio nuevo.
- Runtime: Python
- Build command: `pip install -r requirements.txt`
- Start command: `gunicorn app:app`
- Cargar todas las variables de `.env.example` en Environment (no subir secretos al repositorio).

## Seguridad / limitaciones conocidas
- El bot token nunca se envía al navegador.
- El backend valida que el ticket pertenezca al ID de Discord autenticado antes de leer o enviar.
- Esta versión no admite todavía adjuntos enviados desde la web ni sincronización en vivo por WebSocket; el chat se actualiza al recargar.
- Discord es el almacenamiento, no una base de datos transaccional. No borres canales/mensajes si necesitás conservar historiales.
- Antes de abrir al público, probar permisos y OAuth con una cuenta normal.
