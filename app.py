import os
import re
import secrets
from urllib.parse import urlencode

import requests
from flask import Flask, render_template, redirect, request, session, url_for, flash, jsonify

app = Flask(__name__)
app.secret_key = os.getenv("FLASK_SECRET_KEY") or secrets.token_hex(32)
app.config.update(
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=os.getenv("COOKIE_SECURE", "true").lower() == "true",
)

DISCORD_API = "https://discord.com/api/v10"
CLIENT_ID = os.getenv("DISCORD_CLIENT_ID", "").strip()
CLIENT_SECRET = os.getenv("DISCORD_CLIENT_SECRET", "").strip()
BOT_TOKEN = os.getenv("DISCORD_TOKEN", "").strip()
REDIRECT_URI = os.getenv("DISCORD_REDIRECT_URI", "").strip()
GUILD_ID = os.getenv("DISCORD_GUILD_ID", "1558770815678283868").strip()
USED_CHANNEL = os.getenv("USED_VEHICLES_CHANNEL_ID", "1560447325912961214").strip()
IMPORTED_CHANNEL = os.getenv("IMPORTED_VEHICLES_CHANNEL_ID", "1560447082060447835").strip()
TICKET_CATEGORY = os.getenv("TICKET_CATEGORY_ID", "1561573807724953620").strip()
STAFF_ROLE = os.getenv("TICKET_STAFF_ROLE_ID", "1558775758904893501").strip()
HTTP = requests.Session()
HTTP.headers.update({"User-Agent": "CouttSchutzWeb/1.1"})


def api_headers(user=False):
    token = session.get("access_token") if user else BOT_TOKEN
    return {"Authorization": f"Bearer {token}" if user else f"Bot {token}"}


def discord_get(path, user=False, params=None):
    response = HTTP.get(DISCORD_API + path, headers=api_headers(user), params=params, timeout=20)
    response.raise_for_status()
    return response.json()


def discord_post(path, payload):
    response = HTTP.post(DISCORD_API + path, headers={**api_headers(), "Content-Type": "application/json"}, json=payload, timeout=20)
    response.raise_for_status()
    return response.json()


def logged_in():
    return bool(session.get("discord_user"))


def login_required():
    if not logged_in():
        return redirect(url_for("login"))
    return None


@app.context_processor
def inject_user():
    return {"current_user": session.get("discord_user")}


def extract_message_text(msg):
    parts = [msg.get("content", "")]
    for embed in msg.get("embeds", []):
        parts.extend([embed.get("title", ""), embed.get("description", "")])
        for field in embed.get("fields", []):
            parts.append(f"{field.get('name', '')}: {field.get('value', '')}")
    def walk(items):
        result = []
        for item in items or []:
            if item.get("content"):
                result.append(item["content"])
            result.extend(walk(item.get("components", [])))
        return result
    parts.extend(walk(msg.get("components", [])))
    return "\n".join(p for p in parts if p)


def message_image(msg):
    for embed in msg.get("embeds", []):
        if embed.get("image", {}).get("url"):
            return embed["image"]["url"]
        if embed.get("thumbnail", {}).get("url"):
            return embed["thumbnail"]["url"]
    if msg.get("attachments"):
        return msg["attachments"][0].get("proxy_url") or msg["attachments"][0].get("url")
    def walk(items):
        for item in items or []:
            media_url = item.get("media", {}).get("url")
            if media_url:
                return media_url
            found = walk(item.get("components", []))
            if found:
                return found
        return None
    return walk(msg.get("components", []))


def read_vehicle_channel(kind, channel_id):
    if not BOT_TOKEN or not channel_id:
        return [], f"Falta configurar el bot o el canal de {kind.lower()} en Render."
    try:
        messages = discord_get(f"/channels/{channel_id}/messages", params={"limit": 100})
        vehicles = []
        for msg in messages:
            if msg.get("author", {}).get("bot") is not True:
                continue
            raw = extract_message_text(msg)
            if not raw.strip():
                continue
            lines = [line.strip() for line in raw.splitlines() if line.strip()]
            title = next((re.sub(r"^[#*\s]+", "", line) for line in lines if line.startswith(("#", "**"))), "Vehículo publicado")
            price_match = re.search(r"(?:precio|valor|costo)\s*(?:de\s*(?:importaci[oó]n)\s*)?[:\-–]?\s*([^\n]+)", raw, re.I)
            price = price_match.group(1).strip().strip("*_") if price_match else "Consultar"
            vehicles.append({
                "id": msg["id"], "title": title[:120], "price": price[:120],
                "kind": kind, "image": message_image(msg), "text": raw[:2000],
                "url": f"https://discord.com/channels/{GUILD_ID}/{channel_id}/{msg['id']}",
            })
        vehicles.sort(key=lambda item: int(item["id"]), reverse=True)
        return vehicles, None
    except requests.HTTPError as exc:
        status = exc.response.status_code if exc.response is not None else "desconocido"
        return [], f"Discord rechazó la lectura del canal de {kind.lower()} (HTTP {status}). Revisá que el bot tenga Ver canal y Leer historial de mensajes."
    except requests.RequestException:
        return [], f"No se pudo conectar con Discord para cargar {kind.lower()}."


@app.route("/")
def index():
    used, used_error = read_vehicle_channel("Usados", USED_CHANNEL)
    imported, imported_error = read_vehicle_channel("Importaciones", IMPORTED_CHANNEL)
    selected = request.args.get("tipo", "usados").lower()
    if selected not in ("usados", "importaciones"):
        selected = "usados"
    vehicles = used if selected == "usados" else imported
    errors = [error for error in (used_error, imported_error) if error]
    return render_template("index.html", vehicles=vehicles, selected=selected, errors=errors)


@app.route("/login")
def login():
    if not all((CLIENT_ID, CLIENT_SECRET, REDIRECT_URI, GUILD_ID)):
        flash("Falta configurar DISCORD_CLIENT_ID, DISCORD_CLIENT_SECRET, DISCORD_REDIRECT_URI o DISCORD_GUILD_ID en Render.")
        return redirect(url_for("index"))
    state = secrets.token_urlsafe(32)
    session["oauth_state"] = state
    params = {
        "client_id": CLIENT_ID,
        "redirect_uri": REDIRECT_URI,
        "response_type": "code",
        "scope": "identify guilds",
        "state": state,
        "prompt": "consent",
    }
    return redirect("https://discord.com/oauth2/authorize?" + urlencode(params))


@app.route("/oauth/callback")
def oauth_callback():
    if request.args.get("error"):
        return "Discord canceló o rechazó la autorización. Volvé a la web e intentá nuevamente.", 400
    returned_state = request.args.get("state")
    expected_state = session.pop("oauth_state", None)
    if not expected_state or not returned_state or not secrets.compare_digest(returned_state, expected_state):
        return "La sesión de inicio de sesión expiró o la cookie no llegó correctamente. Revisá COOKIE_SECURE=true y que uses siempre el mismo dominio HTTPS de Render. Volvé a iniciar sesión.", 400
    code = request.args.get("code")
    if not code:
        return "Discord no devolvió el código de autorización. Volvé a intentarlo.", 400
    try:
        token_response = HTTP.post(
            f"{DISCORD_API}/oauth2/token",
            data={"client_id": CLIENT_ID, "client_secret": CLIENT_SECRET,
                  "grant_type": "authorization_code", "code": code,
                  "redirect_uri": REDIRECT_URI},
            headers={"Content-Type": "application/x-www-form-urlencoded"}, timeout=20,
        )
        if not token_response.ok:
            detail = token_response.json().get("error_description") or token_response.json().get("error") or f"HTTP {token_response.status_code}"
            return f"Discord no aceptó el código OAuth2: {detail}. Verificá que el Redirect URI de Developer Portal coincida exactamente con DISCORD_REDIRECT_URI en Render.", 400
        token_data = token_response.json()
        session.clear()
        session["access_token"] = token_data["access_token"]
        user = discord_get("/users/@me", user=True)
        guilds = discord_get("/users/@me/guilds", user=True)
        if not any(str(guild.get("id")) == str(GUILD_ID) for guild in guilds):
            session.clear()
            return "Iniciaste sesión con Discord, pero esa cuenta no pertenece al servidor configurado en DISCORD_GUILD_ID.", 403
        session["discord_user"] = {
            "id": user["id"], "username": user.get("global_name") or user["username"],
            "avatar": user.get("avatar"),
        }
        return redirect(url_for("index"))
    except requests.HTTPError as exc:
        status = exc.response.status_code if exc.response is not None else "desconocido"
        session.clear()
        return f"Discord rechazó una consulta de usuario (HTTP {status}). Revisá los permisos OAuth2 y volvé a probar.", 400
    except (requests.RequestException, KeyError, ValueError):
        session.clear()
        return "No se pudo completar el inicio de sesión por un error de conexión o respuesta de Discord. Revisá los logs de Render.", 502


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("index"))


def owned_ticket():
    uid = session["discord_user"]["id"]
    channels = discord_get(f"/guilds/{GUILD_ID}/channels")
    for channel in channels:
        if channel.get("type") == 0 and channel.get("parent_id") == TICKET_CATEGORY and (channel.get("topic") or "").startswith(f"ticket:{uid}:"):
            return channel
    return None


@app.route("/contact", methods=["GET", "POST"])
def contact():
    guard = login_required()
    if guard:
        return guard
    if request.method == "POST":
        try:
            existing = owned_ticket()
            if existing:
                flash("Ya tenés un ticket abierto. Podés continuar la conversación.")
                return redirect(url_for("ticket", channel_id=existing["id"]))
            user = session["discord_user"]
            safe = re.sub(r"[^a-z0-9-]", "-", user["username"].lower())[:40].strip("-") or "cliente"
            overwrites = [
                {"id": GUILD_ID, "type": 0, "deny": "1024"},
                {"id": user["id"], "type": 1, "allow": "68608"},
                {"id": STAFF_ROLE, "type": 0, "allow": "68608"},
            ]
            payload = {"name": f"web-{safe}", "type": 0, "parent_id": TICKET_CATEGORY,
                       "topic": f"ticket:{user['id']}:web", "permission_overwrites": overwrites}
            channel = discord_post(f"/guilds/{GUILD_ID}/channels", payload)
            discord_post(f"/channels/{channel['id']}/messages", {"content": f"Nuevo contacto iniciado desde la web por <@{user['id']}>."})
            return redirect(url_for("ticket", channel_id=channel["id"]))
        except requests.HTTPError as exc:
            status = exc.response.status_code if exc.response is not None else "desconocido"
            flash(f"Discord no pudo crear el ticket (HTTP {status}). Revisá permisos del bot, categoría y rol de staff.")
    return render_template("contact.html")


@app.route("/ticket/<channel_id>")
def ticket(channel_id):
    guard = login_required()
    if guard:
        return guard
    try:
        channel = owned_ticket()
        if not channel or channel["id"] != channel_id:
            return "Ticket no encontrado o no te pertenece.", 404
        messages = discord_get(f"/channels/{channel_id}/messages", params={"limit": 100})
        messages.reverse()
        return render_template("ticket.html", channel=channel, messages=messages)
    except requests.HTTPError:
        return "No se pudo leer el ticket. Revisá los permisos del bot.", 502


@app.route("/ticket/<channel_id>/send", methods=["POST"])
def send_message(channel_id):
    guard = login_required()
    if guard:
        return guard
    try:
        channel = owned_ticket()
        if not channel or channel["id"] != channel_id:
            return jsonify(error="No autorizado"), 403
        content = request.form.get("content", "").strip()
        if content and len(content) <= 2000:
            discord_post(f"/channels/{channel_id}/messages", {"content": content, "allowed_mentions": {"parse": []}})
    except requests.HTTPError:
        flash("No se pudo enviar el mensaje a Discord.")
    return redirect(url_for("ticket", channel_id=channel_id))


@app.route("/health")
def health():
    return jsonify(status="ok")


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.getenv("PORT", "10000")))
