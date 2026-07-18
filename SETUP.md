# Admin Dashboard — Setup

The dashboard runs inside the same bot process, in a background thread, and
edits the same `config.json` the bot already reads. Saving in the dashboard
takes effect immediately — no restart needed.

## 1. Create a Discord OAuth2 app (or reuse your bot's app)

1. Go to https://discord.com/developers/applications and open your bot's application
   (the same one whose token is in `DISCORD_TOKEN`).
2. Left sidebar → **OAuth2** → **General**.
3. Copy the **Client ID** and **Client Secret** — you'll need both.
4. Under **Redirects**, click **Add Redirect** and add:
   - `https://<your-app-name>.onrender.com/callback` (swap in your real Render URL)
   - For local testing, also add `http://localhost:5000/callback`
5. Save changes.

## 2. Get your server's ID

In Discord, enable Developer Mode (User Settings → Advanced → Developer Mode),
then right-click your server icon → **Copy Server ID**. This is your
`DISCORD_GUILD_ID` — it's what the dashboard checks admin permissions against.

## 3. Environment variables

Copy `.env.example` to `.env` locally, or add these as environment variables
in your host's dashboard (Render: **Environment** tab):

| Variable | Value |
|---|---|
| `DISCORD_TOKEN` | your bot token (already have this) |
| `DISCORD_CLIENT_ID` | from step 1 |
| `DISCORD_CLIENT_SECRET` | from step 1 |
| `DISCORD_REDIRECT_URI` | `https://<your-app-name>.onrender.com/callback` |
| `DISCORD_GUILD_ID` | from step 2 |
| `FLASK_SECRET_KEY` | any long random string — run `python -c "import secrets; print(secrets.token_hex(32))"` |

Render sets `PORT` for you automatically, so you don't need to set it there.

## 4. Where to deploy

**Correction from an earlier version of this guide:** Render's free tier
isn't actually a good fit here. Free web services on Render sleep after
~15 minutes with no *inbound HTTP* traffic — and since your bot only holds
an outbound Discord websocket (no inbound HTTP unless someone's actively on
the dashboard), Render would kill the whole process regularly. Fine for
testing, not for a bot you want running 24/7.

**Recommended:** Oracle Cloud's Always Free tier — a real VM that never
sleeps and costs nothing indefinitely. See **`ORACLE_DEPLOY.md`** in this
folder for the full step-by-step (VM setup, opening ports, HTTPS via Caddy,
running the bot as a systemd service so it survives reboots).

## 5. Who can log in

Anyone can click "Sign in with Discord," but after login the dashboard checks
whether that user has **Administrator** or **Manage Server** permission in
the server matching `DISCORD_GUILD_ID`. Everyone else gets turned away with
a message — no separate password list to maintain.

## 6. Using it

Once an admin logs in, they land on `/dashboard`: a form for every piece of
text, color, and image URL the bot uses (button, embed, all messages, the
`/giveaway start` form, and the color-picker screen), with a live preview of
the giveaway embed on the right. **Save changes** writes `config.json` and
updates the running bot instantly.
