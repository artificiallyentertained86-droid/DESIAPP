# Putting DesiPlate online for the pilot

For the pilot (20 to 30 people, spec section 12), the server runs on a small rented Linux machine (a VPS) with its own web address, and the app is given to the pilot users as an Android file (APK) built to talk to that address. Allow half a day the first time. The decisions are in `DECISIONS.md` (D8.15, D8.16) and the security steps in `SECURITY.md`.

## What you need

- **A VPS** with Ubuntu 24.04, 2 CPUs, 4 GB memory and 40 GB disk: any provider with a data centre near Pakistan (for example in the Gulf, Singapore or Europe) works. Cost is roughly USD 10 to 25 a month.
- **A domain name**, for example `desiplate.pk`, and access to its DNS settings.
- **An email-sending service** (SMTP) for sign-in codes, for example Brevo, Mailgun, Amazon SES or your organisation's mail server.
- **An Anthropic API key** (console.anthropic.com) for the vision model.
- The pilot's **invite list**: the participants' emails, or the clinic's email domain.

## 1. Point the domain at the server

In your domain's DNS settings, add an **A record**: name `api`, value = your VPS's IP address. After a few minutes `api.desiplate.pk` (your name) leads to the server.

## 2. Install Docker on the server

Connect with SSH (`ssh root@<server-ip>`), then:

```bash
curl -fsSL https://get.docker.com | sh
```

Only ports 22 (SSH), 80 and 443 should be open. On Ubuntu:

```bash
ufw allow OpenSSH && ufw allow 80 && ufw allow 443 && ufw enable
```

## 3. Copy the project and write `.env`

```bash
git clone https://github.com/<you>/DESIAPP.git desiplate && cd desiplate
cp .env.example .env
nano .env
```

First set `DOMAIN` and `POSTGRES_PASSWORD` (the table below) and save (Ctrl+O, Enter, Ctrl+X): the other commands need them. Then:

```bash
docker compose -f docker-compose.prod.yml build api
docker compose -f docker-compose.prod.yml run --rm --no-deps api python -m scripts.new_secrets
```

That prints `JWT_SECRET=…` and `IMAGE_ENCRYPTION_KEY=…`. Open `.env` again and set the rest:

| Setting | Value |
| --- | --- |
| `DOMAIN` | `api.desiplate.pk` (your address, no https://) |
| `POSTGRES_PASSWORD` | a long random password |
| `JWT_SECRET`, `IMAGE_ENCRYPTION_KEY` | the two printed lines. **Keep a copy of the image key somewhere safe and offline:** without it stored photos cannot be read |
| `OTP_DELIVERY` | `smtp`, with `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_FROM` from your email service |
| `VISION_PROVIDER`, `VISION_MODEL`, `ANTHROPIC_API_KEY` | `anthropic`, the model name (check docs.claude.com) and your key |
| `ADMIN_USERS` | made with `docker compose -f docker-compose.prod.yml run --rm --no-deps api python -m scripts.admin_password dietitian` (one entry per person) |
| `SIGNUP_ALLOWLIST` | the invited emails and/or `@clinic-domain.pk`, comma-separated |

`APP_ENV` is set to `production` by the compose file. The server refuses to start if any secret is missing or still a development value, and says which.

## 4. Start it

```bash
docker compose -f docker-compose.prod.yml up -d --build
docker compose -f docker-compose.prod.yml logs -f api   # Ctrl+C to stop watching
```

Then open `https://api.desiplate.pk/v1/health` in a browser: `"status":"ok"`. The padlock shows the HTTPS certificate Caddy fetched by itself. The admin page is at `https://api.desiplate.pk/admin`.

Work through the manual list in `SECURITY.md` now (SSL Labs test, closed ports, admin accounts, backups) and write the date next to each line.

## 5. Build the app for the pilot users

On your Windows computer, in the `mobile` folder:

```
flutter build apk --release --dart-define=API_BASE_URL=https://api.desiplate.pk
```

The file is `mobile\build\app\outputs\flutter-apk\app-release.apk`. Rename it `DesiPlate-pilot.apk` and share it with the participants (WhatsApp, email or a download link). On their phone they open it and allow **Install unknown apps** when Android asks.

- Always build updates **on the same computer**: Android only accepts an update signed with the same key, and for the pilot that key lives in your computer's Android settings. Before the Play Store, a proper release key is made (SECURITY.md M8).
- The release app talks only HTTPS; it cannot reach a plain `http://` server.

## 6. Every week during the pilot

- **Admin → Reports**: review each "wrong result" with the dietitian, fix the food table or portions, write what was done, mark reviewed.
- **Admin → Pilot**: active people, scans, how often users change the scanned items, time to save, and week-4 use. **Download CSV** keeps a copy.
- **Backup** the database (and keep the copy off the server):

  ```bash
  docker compose -f docker-compose.prod.yml exec -T db pg_dump -U desiplate desiplate | gzip > backup-$(date +%F).sql.gz
  ```

## Updating the server

```bash
cd desiplate && git pull
docker compose -f docker-compose.prod.yml up -d --build
```

Database changes are applied automatically when the API starts.
