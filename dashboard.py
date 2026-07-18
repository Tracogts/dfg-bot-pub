import os
import secrets
from functools import wraps

import requests
from flask import Flask, redirect, request, session, url_for, render_template, jsonify

import config

DISCORD_API = "https://discord.com/api"

# Bitwise Discord permission flags we care about.
PERM_ADMINISTRATOR = 0x8
PERM_MANAGE_GUILD = 0x20

# Fields we allow the dashboard to write, and which of them must be valid hex colors.
ALLOWED_SECTIONS = {"button", "colors", "embed", "messages", "modal", "setup"}
HEX_COLOR_FIELDS = {
    ("colors", "active"),
    ("colors", "ended"),
    ("colors", "cancelled"),
}


def create_app() -> Flask:
    app = Flask(__name__)
    app.secret_key = os.getenv("FLASK_SECRET_KEY") or secrets.token_hex(32)

    client_id = os.getenv("DISCORD_CLIENT_ID")
    client_secret = os.getenv("DISCORD_CLIENT_SECRET")
    redirect_uri = os.getenv("DISCORD_REDIRECT_URI")
    guild_id = os.getenv("DISCORD_GUILD_ID")

    def login_required(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            if not session.get("is_admin"):
                return redirect(url_for("login"))
            return view(*args, **kwargs)
        return wrapped

    @app.get("/")
    def index():
        if session.get("is_admin"):
            return redirect(url_for("dashboard"))
        return render_template("login.html", error=request.args.get("error"))

    @app.get("/login")
    def login():
        if not client_id or not redirect_uri:
            return render_template(
                "login.html",
                error="The bot admin hasn't configured DISCORD_CLIENT_ID / DISCORD_REDIRECT_URI yet.",
            )
        state = secrets.token_urlsafe(16)
        session["oauth_state"] = state
        params = {
            "client_id": client_id,
            "redirect_uri": redirect_uri,
            "response_type": "code",
            "scope": "identify guilds",
            "state": state,
            "prompt": "none",
        }
        query = "&".join(f"{k}={requests.utils.quote(str(v))}" for k, v in params.items())
        return redirect(f"{DISCORD_API}/oauth2/authorize?{query}")

    @app.get("/callback")
    def callback():
        error = request.args.get("error")
        if error:
            return redirect(url_for("index", error="Login was cancelled."))

        code = request.args.get("code")
        state = request.args.get("state")
        if not code or not state or state != session.get("oauth_state"):
            return redirect(url_for("index", error="Login session expired, please try again."))

        token_resp = requests.post(
            f"{DISCORD_API}/oauth2/token",
            data={
                "client_id": client_id,
                "client_secret": client_secret,
                "grant_type": "authorization_code",
                "code": code,
                "redirect_uri": redirect_uri,
            },
            headers={"Content-Type": "application/x-www-form-urlencoded"},
            timeout=10,
        )
        if token_resp.status_code != 200:
            return redirect(url_for("index", error="Discord login failed. Please try again."))

        access_token = token_resp.json().get("access_token")
        auth_header = {"Authorization": f"Bearer {access_token}"}

        user_resp = requests.get(f"{DISCORD_API}/users/@me", headers=auth_header, timeout=10)
        guilds_resp = requests.get(f"{DISCORD_API}/users/@me/guilds", headers=auth_header, timeout=10)
        if user_resp.status_code != 200 or guilds_resp.status_code != 200:
            return redirect(url_for("index", error="Couldn't verify your Discord account. Please try again."))

        user = user_resp.json()
        guilds = guilds_resp.json()

        target_guild = next((g for g in guilds if str(g.get("id")) == str(guild_id)), None)
        if not target_guild:
            return redirect(url_for("index", error="You're not a member of this server."))

        perms = int(target_guild.get("permissions", 0))
        is_admin = bool(perms & PERM_ADMINISTRATOR) or bool(perms & PERM_MANAGE_GUILD)
        if not is_admin:
            return redirect(url_for("index", error="You need Administrator or Manage Server permission on this server to access the dashboard."))

        session["is_admin"] = True
        session["username"] = user.get("username", "Admin")
        session["avatar"] = user.get("avatar")
        session["user_id"] = user.get("id")
        session.pop("oauth_state", None)
        return redirect(url_for("dashboard"))

    @app.get("/logout")
    def logout():
        session.clear()
        return redirect(url_for("index"))

    @app.get("/dashboard")
    @login_required
    def dashboard():
        return render_template(
            "dashboard.html",
            username=session.get("username"),
            avatar=session.get("avatar"),
            user_id=session.get("user_id"),
            config=config.get_config_dict(),
        )

    @app.get("/api/config")
    @login_required
    def api_get_config():
        return jsonify(config.get_config_dict())

    @app.post("/api/config")
    @login_required
    def api_save_config():
        payload = request.get_json(silent=True)
        if not isinstance(payload, dict):
            return jsonify({"ok": False, "error": "Invalid request body."}), 400

        cleaned = {}
        for section, value in payload.items():
            if section not in ALLOWED_SECTIONS:
                continue
            if not isinstance(value, dict):
                return jsonify({"ok": False, "error": f"'{section}' must be an object."}), 400
            cleaned[section] = value

        for section, field in HEX_COLOR_FIELDS:
            value = cleaned.get(section, {}).get(field)
            if value is not None and not config.is_valid_hex_color(value):
                return jsonify({"ok": False, "error": f"'{field}' under '{section}' must be a hex color like #5865F2."}), 400

        presets = cleaned.get("colors", {}).get("presets")
        if isinstance(presets, dict):
            for name, hex_value in presets.items():
                if not config.is_valid_hex_color(hex_value):
                    return jsonify({"ok": False, "error": f"Preset '{name}' has an invalid hex color."}), 400

        try:
            new_config = config.save_config(cleaned)
        except OSError as e:
            return jsonify({"ok": False, "error": f"Couldn't write config.json: {e}"}), 500

        return jsonify({"ok": True, "config": new_config})

    return app


if __name__ == "__main__":
    application = create_app()
    port = int(os.getenv("PORT", 5000))
    application.run(host="0.0.0.0", port=port, debug=bool(os.getenv("FLASK_DEBUG")))
