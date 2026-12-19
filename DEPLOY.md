# Deploying Chapter & Quill (Render + Neon Postgres)

This build keeps **nothing important on the server's disk**: the database is
Postgres on Neon, and the transfer receipts a customer uploads are stored in
that database too. A deploy, a restart or a free host spinning the app down
loses nothing.

---

## 1. Build command

```
pip install -r requirements.txt
```

## 2. Start command

```
python bootstrap.py && gunicorn wsgi:app --bind 0.0.0.0:$PORT --workers 2 --threads 4 --timeout 60
```

`bootstrap.py` creates the tables and fills a brand-new database with the
catalogue, the reviews and the admin account. It is idempotent: on every later
boot it finds everything already there and changes nothing.

`render.yaml` in this folder holds both commands, the health check and every
variable, so on Render you can use **New + → Blueprint** and pick the
repository instead of typing anything.

The app is served by gunicorn, never by the Flask development server (which is
single-process and refuses to start when `APP_ENV=production`).

---

## 3. Environment variables

Paste these in the Render dashboard (or let `render.yaml` create the empty
slots). **No secret is ever in this repository.**

### Required

| Variable | What it is |
| --- | --- |
| `DATABASE_URL` | The Neon connection string, including `?sslmode=require`. The app adds `sslmode=require` itself when it is missing, and accepts Neon's `postgres://` prefix. |
| `SECRET_KEY` | Long random string (48+ characters). Signs the session cookie. **Keep it stable**: changing it signs every customer out. `render.yaml` generates one. Make your own with `python -c "import secrets; print(secrets.token_urlsafe(48))"`. |
| `ADMIN_EMAIL` | The store owner's login for `/admin`. Created on the first boot. |
| `ADMIN_PASSWORD` | Its password. Hashed in the database; never stored anywhere else. Changing this variable later does **not** change an existing password. |
| `APP_ENV` | `production`. Turns on secure cookies, the https scheme, the proxy fix, and the check that `SECRET_KEY` is real. |

### Recommended

| Variable | Value / meaning |
| --- | --- |
| `TRUST_PROXY` | `1`. Render terminates TLS in front of the app; without this, links say `http://` and the session cookie is dropped. |
| `COOKIE_SECURE` | `1`. Default is already `1` when `APP_ENV=production`. |
| `PYTHON_VERSION` | `3.11.9`. |
| `STORE_NAME` | `Chapter & Quill` |
| `STORE_TIMEZONE` | `Africa/Cairo` — the timezone order times are shown in. |
| `PUBLIC_BASE_URL` | `https://<your-service>.onrender.com` — used in the links inside order emails. |
| `FREE_SHIPPING_THRESHOLD` | `1500` (EGP). |
| `SHIPPING_RATES_JSON` | Courier price per governorate, e.g. `{"Cairo": 50, "Giza": 45}`. An order cannot be placed for a governorate that is missing here. |
| `CONTACT_EMAIL`, `CONTACT_PHONE`, `CONTACT_ADDRESS` | Shown in the footer and used as reply-to. |
| `RECEIPT_MAX_MB` | `8`. Largest transfer receipt accepted. |

### Optional

| Variable | Meaning |
| --- | --- |
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_SECURITY`, `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_FROM`, `SMTP_FROM_NAME`, `STORE_EMAIL`, `REPLY_TO`, `MAIL_ASYNC` | Order emails. With `SMTP_HOST` empty the shop still works: orders are placed, no email is sent. |
| `TRANSFER_ENABLED`, `TRANSFER_BANK_NAME`, `TRANSFER_ACCOUNT_NAME`, `TRANSFER_ACCOUNT_NUMBER`, `TRANSFER_IBAN`, `TRANSFER_INSTAPAY`, `TRANSFER_INSTRUCTIONS`, `TRANSFER_INSTRUCTIONS_AR` | Bank transfer / InstaPay. **The option stays hidden until every field is a real value** (a blank or a `PLACEHOLDER` line keeps it off the checkout page). All of them can also be edited later in the admin, where they win over the environment. |

`RECEIPT_UPLOAD_DIR` is no longer used: receipts live in the database.

---

## 4. First deploy, in order

1. **Neon**: create a project (region `eu-central-1` / Frankfurt pairs well with
   a Frankfurt Render service). Copy the connection string from the dashboard.
2. **GitHub**: push this folder to a repository. `.gitignore` already keeps
   `.env`, `instance/` and `__pycache__` out.
3. **Render**: New + → Blueprint → pick the repository. It reads `render.yaml`.
   Fill in the variables marked `sync: false` (at minimum `DATABASE_URL`,
   `ADMIN_EMAIL`, `ADMIN_PASSWORD`, `SHIPPING_RATES_JSON`).
4. Wait for the deploy. The log should end with `bootstrap: database ready`,
   `books : 15 in 7 categories`, `admins : 1`, then gunicorn's `Listening at`.
5. Open `https://<service>.onrender.com/healthz` → `{"status": "ok"}`.
6. Open `/account/login` and sign in with `ADMIN_EMAIL` / `ADMIN_PASSWORD`.
   `/admin` is the dashboard; `/admin/transfer` is where the bank details are
   edited.
7. Place one real test order with a transfer receipt, then open that receipt
   from the admin dashboard. That proves the database round-trip end to end.

## 5. What the free plans do

- **Render free**: the service sleeps after ~15 minutes without traffic. The
  next visitor waits ~30–60 seconds for it to wake. Nothing is lost: the start
  command re-runs, finds the database already prepared, and serves.
- **Neon free**: the database suspends when idle and wakes in about a second.
  The app reconnects on its own (`pool_pre_ping`).
- Storage: Neon free includes 0.5 GB. A receipt is capped at 8 MB; the
  catalogue is a few megabytes of text.
- Backups: Neon keeps a short restore window on the free plan; a branch or
  `pg_dump "$DATABASE_URL" > backup.sql` before any big change is enough.

## 6. What is still not done

- No custom domain yet: the free `onrender.com` address is what you get.
- No email until the SMTP variables are set.
- Images (book covers, fonts) ship inside the build, so they are served by the
  app itself; nothing needs a file host.
