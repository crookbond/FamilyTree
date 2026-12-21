# Hosting FamilyTree on your own computer, with Google and phone sign-in

**Sign in with Google, or with a mobile number (a code sent by text, through Firebase).
FamilyTree stores no passwords.** (Email + password
sign-in exists only on the test database, for its seeded test accounts; `PASSWORD_LOGIN`.)

One process serves everything: `backend/serve.py` runs the API **and** the built web app on
one port (default 8080) with waitress, a production web server that works on Windows.
The development setup (`npm run dev` on 3000, `python app.py` on 5000) still works as before.

## 1. Run it

```powershell
cd frontend; npm run build; cd ..
powershell -ExecutionPolicy Bypass -File backend\scripts\start-familytree.ps1
```

Open http://localhost:8080. The script starts Neo4j if it isn't running, builds the web app
if there is no build yet, and always uses the **prod** database. Logs: `backend\logs\`.
After pulling new code, add `-Build` to rebuild the web app.

## 2. Start it automatically

```powershell
powershell -ExecutionPolicy Bypass -File backend\scripts\install-autostart.ps1
Start-ScheduledTask -TaskName FamilyTree
```

This adds a Scheduled Task for your Windows account that starts FamilyTree when you sign
in, hidden, and restarts it if it stops. Undo with `install-autostart.ps1 -Remove`.
(It starts at *sign-in*, not at boot, so Neo4j Desktop's files under your profile are
available. Set Windows to sign you in automatically if the machine reboots unattended.)

## 3. Let family reach it

Google sign-in needs either `http://localhost` (this computer only) or a real **https**
address. A bare IP such as `http://192.168.1.20:8080` is refused by Google. Pick one:

| Option | Address | Cost | Notes |
|---|---|---|---|
| **Cloudflare Tunnel** | `https://family.yourdomain.com` | free (domain ~$10/yr) | No router changes; home IP hidden; https included |
| **Tailscale Funnel** | `https://<pc>.<tailnet>.ts.net` | free | No domain needed; no router changes |
| Port forward + DuckDNS + Caddy | `https://you.duckdns.org` | free | Opens your router; you look after it |

Cloudflare Tunnel, once `cloudflared` is installed and your domain is on Cloudflare:

```powershell
cloudflared tunnel login
cloudflared tunnel create familytree
cloudflared tunnel route dns familytree family.yourdomain.com
cloudflared tunnel run --url http://localhost:8080 familytree
```

(`cloudflared service install` runs the tunnel as a Windows service.)

Tailscale Funnel: install Tailscale, then `tailscale funnel --bg 8080`.

Behind a tunnel, leave `--lan` off: the tunnel connects from this computer, so nothing else
needs to reach port 8080. Then set in `backend\.env`:

```
FRONTEND_URL=https://family.yourdomain.com
BEHIND_HTTPS=1
```

## 4. Turn on Google sign-in

1. Go to https://console.cloud.google.com and create a project (any name).
2. **APIs & Services → OAuth consent screen**: External; app name "FamilyTree"; your email
   as support and developer contact. Scopes: none beyond the default (email, profile,
   openid), so Google does not need to review the app.
3. **Credentials → Create credentials → OAuth client ID → Web application**.
   Under **Authorized JavaScript origins** add every address people open the site on, e.g.
   `https://family.yourdomain.com`, `http://localhost:8080`, `http://localhost:3000`.
   No redirect URIs are needed (the button uses a popup).
4. Copy the **Client ID** (ends in `.apps.googleusercontent.com`) into `backend\.env`:
   `GOOGLE_CLIENT_ID=...`. There is no client secret to store: the sign-in button
   only needs the id, which is public by design.
5. Restart FamilyTree. "Continue with Google" appears on the login page.
6. While the consent screen is in **Testing**, only the Google accounts listed under
   **Test users** can sign in (up to 100). Press **Publish app** to let anyone with the
   link sign in; basic sign-in scopes don't need Google's verification.

### What happens at sign-in

- The server checks the token with Google's library: Google's signature, not expired, made
  for *your* client id, from Google, with a verified email. Anything else is refused.
- **Returning user** → their account, found by Google's permanent id for them.
- **Account from before Google-only** (made with a password) with the same email → Google is
  linked to it and its stored password hash is **deleted**. Their profile and tree stay.
- **New person** → an account is made at once. If family already added a profile with their
  email, they claim it; otherwise they get a new profile with their Google name.
- Password sign-in and registering with a password are refused (403).
- Google passwords and Google access tokens never reach this server; only name and email.
- Someone whose old account email isn't a Google account signs in with any Google account
  and gets a new account; the profile they had can then be handed over (not automatic yet).

## 5. Turn on phone sign-in (optional)

Phone sign-in uses Firebase Authentication in the same Google Cloud project. Firebase texts
the code and checks it; the server only checks Firebase's signed token (`services/phone_auth.py`).

1. Go to <https://console.firebase.google.com> → **Add project** → pick the existing Google
   Cloud project (FamilyTree). Google Analytics is not needed.
2. **Build → Authentication → Get started → Sign-in method → Phone → Enable.**
3. **Authentication → Settings → Authorized domains**: add your public address
   (e.g. `you.duckdns.org`). `localhost` is there already.
4. **Project settings → General → Your apps → Web (`</>`)**: register an app (no hosting).
   Copy `apiKey`, `authDomain`, `projectId` and `appId` from the config it shows.
5. Real texts need the pay-as-you-go **Blaze** plan (Project settings → Usage and billing).
   Roughly US$0.07 per text to India; the first 10 a day are free. Set a budget alert.
   For trying it out without texts, add **Phone numbers for testing** under the Phone
   provider (a fictional number + fixed code).
6. Put them in `backend/.env` and restart:

   ```
   FIREBASE_PROJECT_ID=...
   FIREBASE_API_KEY=...
   FIREBASE_AUTH_DOMAIN=....firebaseapp.com
   FIREBASE_APP_ID=...
   ```

   These are public by design (they ship to every browser); the server needs no secret.

### What happens with a phone

- **Returning number** → its account. A number already on an account → phone sign-in is
  linked to it.
- **New number** → asked for a name, then an account is made. If family recorded that number
  on a profile (with or without the country code), they claim it; else a new profile.
- **Edit Profile → Ways to sign in**: add a phone to a Google account, or Google to a phone
  account. Either then opens the same account. A number or Google account that already
  belongs to someone else is refused.

## Checking it

```powershell
curl http://localhost:8080/api/health        # {"environment":"prod","status":"healthy"}
curl http://localhost:8080/api/auth/config   # googleClientId is set when Google is on
```

Tests (test database only): `backend\venv\Scripts\python.exe backend\tests\test_google_login.py`.
