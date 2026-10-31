import os, time, secrets, re
from urllib.parse import urlencode
import requests
from flask import Flask, render_template, redirect, request, session, url_for, flash, jsonify

app = Flask(__name__)
app.secret_key = os.getenv("FLASK_SECRET_KEY", secrets.token_hex(32))
app.config.update(SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax", SESSION_COOKIE_SECURE=os.getenv("COOKIE_SECURE","true").lower()=="true")

DISCORD_API="https://discord.com/api/v10"
CLIENT_ID=os.getenv("DISCORD_CLIENT_ID","")
CLIENT_SECRET=os.getenv("DISCORD_CLIENT_SECRET","")
BOT_TOKEN=os.getenv("DISCORD_TOKEN","")
REDIRECT_URI=os.getenv("DISCORD_REDIRECT_URI","")
GUILD_ID=os.getenv("DISCORD_GUILD_ID","1558770815678283868")
USED_CHANNEL=os.getenv("USED_VEHICLES_CHANNEL_ID","1560447325912961214")
IMPORTED_CHANNEL=os.getenv("IMPORTED_VEHICLES_CHANNEL_ID","1560447082060447835")
TICKET_CATEGORY=os.getenv("TICKET_CATEGORY_ID","1561573807724953620")
STAFF_ROLE=os.getenv("TICKET_STAFF_ROLE_ID","1558775758904893501")

def api_headers(user=False):
    token=session.get("access_token") if user else BOT_TOKEN
    return {"Authorization": f"Bearer {token}" if user else f"Bot {token}", "Content-Type":"application/json"}

def discord_get(path, user=False, params=None):
    r=requests.get(DISCORD_API+path,headers=api_headers(user),params=params,timeout=20)
    r.raise_for_status()
    return r.json()

def discord_post(path, payload, user=False):
    r=requests.post(DISCORD_API+path,headers=api_headers(user),json=payload,timeout=20)
    r.raise_for_status()
    return r.json()

def logged_in():
    return bool(session.get("discord_user"))

def login_required():
    if not logged_in():
        return redirect(url_for("login"))
    return None

@app.context_processor
def inject_user():
    return {"current_user":session.get("discord_user")}

@app.route("/")
def index():
    vehicles=[]
    errors=[]
    for kind, channel in (("Usados",USED_CHANNEL),("Importados",IMPORTED_CHANNEL)):
        try:
            messages=discord_get(f"/channels/{channel}/messages",params={"limit":100})
            for msg in messages:
                if msg.get("author",{}).get("bot") is not True:
                    continue
                embeds=msg.get("embeds",[])
                components=msg.get("components",[])
                raw=" ".join([msg.get("content","")] + [e.get("title","")+" "+e.get("description","") for e in embeds])
                for e in embeds:
                    for f in e.get("fields",[]): raw += " "+f.get("name","")+": "+f.get("value","")
                # Discord Components V2 recursive text extraction
                def walk(items):
                    out=[]
                    for item in items or []:
                        if item.get("content"): out.append(item["content"])
                        out += walk(item.get("components",[]))
                    return out
                raw += " "+" ".join(walk(components))
                if "COUTT & SCHUTZ" not in raw.upper() and not embeds and not components:
                    continue
                title=next((line.strip().lstrip("#* ").strip() for line in raw.splitlines() if line.strip().startswith(("## ","# "))),"Vehículo publicado")
                price_match=re.search(r"(?:precio)\s*[:\-]?\s*([^\n]+)",raw,re.I)
                price=price_match.group(1).strip() if price_match else "Consultar precio"
                image=None
                for e in embeds:
                    if e.get("image"): image=e["image"].get("url")
                    if not image and e.get("thumbnail"): image=e["thumbnail"].get("url")
                if not image and msg.get("attachments"): image=msg["attachments"][0].get("url")
                if not image:
                    for comp in components:
                        if comp.get("type")==12 and comp.get("items"):
                            image=comp["items"][0].get("media",{}).get("url")
                            if image: break
                vehicles.append({"id":msg["id"],"title":title,"price":price,"kind":kind,"image":image,"text":raw[:1600],"url":f"https://discord.com/channels/{GUILD_ID}/{channel}/{msg['id']}"})
        except Exception as exc:
            errors.append(f"No se pudo leer {kind}: {exc}")
    vehicles.sort(key=lambda v:int(v["id"]),reverse=True)
    return render_template("index.html",vehicles=vehicles,errors=errors)

@app.route("/login")
def login():
    if not all((CLIENT_ID,CLIENT_SECRET,REDIRECT_URI)):
        flash("Faltan configurar las variables de Discord OAuth2 en Render.")
        return redirect(url_for("index"))
    state=secrets.token_urlsafe(24); session["oauth_state"]=state
    params={"client_id":CLIENT_ID,"redirect_uri":REDIRECT_URI,"response_type":"code","scope":"identify guilds.members.read","state":state}
    return redirect("https://discord.com/oauth2/authorize?"+urlencode(params))

@app.route("/oauth/callback")
def oauth_callback():
    if request.args.get("state") != session.pop("oauth_state",None):
        return "Estado OAuth inválido.",400
    code=request.args.get("code")
    if not code: return "Autorización cancelada.",400
    r=requests.post(f"{DISCORD_API}/oauth2/token",data={"client_id":CLIENT_ID,"client_secret":CLIENT_SECRET,"grant_type":"authorization_code","code":code,"redirect_uri":REDIRECT_URI},headers={"Content-Type":"application/x-www-form-urlencoded"},timeout=20)
    if not r.ok: return "No se pudo iniciar sesión con Discord.",400
    token=r.json(); session["access_token"]=token["access_token"]
    user=discord_get("/users/@me",user=True)
    try: member=discord_get(f"/users/@me/guilds/{GUILD_ID}/member",user=True)
    except Exception: return "Tu cuenta no pertenece al Discord de Coutt & Schutz.",403
    session["discord_user"]={"id":user["id"],"username":user["username"],"avatar":user.get("avatar"),"roles":member.get("roles",[])}
    return redirect(url_for("index"))

@app.route("/logout")
def logout():
    session.clear(); return redirect(url_for("index"))

def owned_ticket():
    uid=session["discord_user"]["id"]
    channels=discord_get(f"/guilds/{GUILD_ID}/channels")
    for ch in channels:
        if ch.get("type")==0 and ch.get("parent_id")==TICKET_CATEGORY and (ch.get("topic") or "").startswith(f"ticket:{uid}:"):
            return ch
    return None

@app.route("/contact",methods=["GET","POST"])
def contact():
    guard=login_required()
    if guard:return guard
    if request.method=="POST":
        existing=owned_ticket()
        if existing:
            flash("Ya tenés un ticket abierto. Podés continuar la conversación.")
            return redirect(url_for("ticket",channel_id=existing["id"]))
        user=session["discord_user"]; username=user["username"]
        safe=re.sub(r"[^a-z0-9-]","-",username.lower())[:40].strip("-") or "cliente"
        overwrites=[
          {"id":GUILD_ID,"type":0,"deny":"1024"},
          {"id":user["id"],"type":1,"allow":"68608"},
          {"id":STAFF_ROLE,"type":0,"allow":"68608"},
        ]
        payload={"name":f"web-{safe}","type":0,"parent_id":TICKET_CATEGORY,"topic":f"ticket:{user['id']}:web","permission_overwrites":overwrites}
        channel=discord_post(f"/guilds/{GUILD_ID}/channels",payload)
        discord_post(f"/channels/{channel['id']}/messages",{"content":f"<@&{STAFF_ROLE}> Nuevo contacto iniciado desde la web por <@{user['id']}>."})
        return redirect(url_for("ticket",channel_id=channel["id"]))
    return render_template("contact.html")

@app.route("/ticket/<channel_id>")
def ticket(channel_id):
    guard=login_required()
    if guard:return guard
    ch=owned_ticket()
    if not ch or ch["id"]!=channel_id:return "Ticket no encontrado o no te pertenece.",404
    messages=discord_get(f"/channels/{channel_id}/messages",params={"limit":100})
    messages.reverse()
    return render_template("ticket.html",channel=ch,messages=messages)

@app.route("/ticket/<channel_id>/send",methods=["POST"])
def send_message(channel_id):
    guard=login_required()
    if guard:return guard
    ch=owned_ticket()
    if not ch or ch["id"]!=channel_id:return jsonify(error="No autorizado"),403
    content=request.form.get("content","").strip()
    if not content or len(content)>2000:return redirect(url_for("ticket",channel_id=channel_id))
    discord_post(f"/channels/{channel_id}/messages",{"content":content,"allowed_mentions":{"parse":[]}})
    return redirect(url_for("ticket",channel_id=channel_id))

@app.route("/health")
def health(): return jsonify(status="ok")

if __name__=="__main__":
    app.run(host="0.0.0.0",port=int(os.getenv("PORT","10000")))
