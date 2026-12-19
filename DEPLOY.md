# Deploying Chapter & Quill (Vercel + Neon Postgres)

This build keeps **nothing important on the server's disk**: the database is
Postgres on Neon, the transfer receipts a customer uploads are stored in that
database, and every page is served by one Python function. A deploy, a cold
start or a new instance loses nothing.

---

## How Vercel runs it

Vercel detects Flask from `requirements.txt` and loads the app from `wsgi.py` at
the project root (the entrypoint files Vercel looks for are `app.py`, `index.py`,
`server.py`, `main.py`, `wsgi.py`, `asgi.py`). One function answers every path;
`vercel.json` holds its settings.

`api/index.py` is the same application under the name Vercel uses for a
file-based function. It is there for the case where the project's framework
preset is set to **Other** instead of Flask: then add this to `vercel.json` so
every path reaches it, and the site works the same way.

```json
"rewrites": [{ "source": "/(.*)", "destination": "/api/index.py" }]
```

Do not add that line while the preset is Flask: it would send every page to a
path the Flask app does not serve.

| Setting | Value |
| --- | --- |
| Install command | `pip install -r requirements.txt` (Vercel runs it) |
| Build command | `python build_vercel.py` (set in `vercel.json`) |
| Output | none: the Flask function is the whole app |
| Python | `3.12` (`.python-version`) |
| Function duration | 60 s (`vercel.json`); the platform allows up to 300 s on Hobby |
| Health check | `/healthz` |

There is no start command on Vercel, and no shell: the database prepares itself
on the first request (tables, catalogue, admin account, all idempotent), so a
brand-new Neon database comes up as a working shop.

---

## Environment variables

Set these in Vercel → Project → Settings → Environment Variables (Production, and
Preview if you want previews to work). **No secret is in this repository.**

### Required

| Variable | What it is |
| --- | --- |
| `DATABASE_URL` | The Neon connection string, including `?sslmode=require`. The app adds `sslmode=require` itself when it is missing and accepts Neon's `postgres://` prefix. SQLite is refused on Vercel: there is no writable disk. |
| `SECRET_KEY` | Long random string (48+ characters), signs the session cookie. Keep it stable: changing it signs every customer out. `python -c "import secrets; print(secrets.token_urlsafe(48))"`. |
| `ADMIN_EMAIL` | The store owner's login for `/admin`, created on the first request. |
| `ADMIN_PASSWORD` | Its password. Hashed in the database, never stored anywhere else. Changing this variable later does not change an existing password. |
| `APP_ENV` | `production`. Requires a real `SECRET_KEY`, turns on secure cookies and https links, and ignores any `.env` file. |

### Recommended

| Variable | Value / meaning |
| --- | --- |
| `TRUST_PROXY` | `1`. Vercel terminates TLS in front of the function; without this the generated links say `http://`. |
| `COOKIE_SECURE` | `1` (the default when `APP_ENV=production`). |
| `STORE_NAME` | `Chapter & Quill` |
| `STORE_TIMEZONE` | `Africa/Cairo` — the timezone order times are shown in. |
| `PUBLIC_BASE_URL` | `https://<project>.vercel.app` — used in the links inside order emails. |
| `FREE_SHIPPING_THRESHOLD` | `1500` (EGP). |
| `SHIPPING_RATES_JSON` | Courier price per governorate, e.g. `{"Cairo": 50, "Giza": 45}`. An order cannot be placed for a governorate missing here. |
| `CONTACT_EMAIL`, `CONTACT_PHONE`, `CONTACT_ADDRESS` | Shown in the footer, used as reply-to. |
| `RECEIPT_MAX_MB` | `4`. Vercel rejects a request body over 4.5 MB before the app sees it, so this default is smaller here than on a normal server. A bigger photo is re-encoded in the browser (and again on the server) before it is stored. |

### Optional

| Variable | Meaning |
| --- | --- |
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_SECURITY`, `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_FROM`, `SMTP_FROM_NAME`, `STORE_EMAIL`, `REPLY_TO` | Order emails. With `SMTP_HOST` empty the shop works and sends nothing. On Vercel the mail is sent inline before the response (a background thread would be frozen when the function returns), so `MAIL_ASYNC` is ignored there. |
| `TRANSFER_ENABLED`, `TRANSFER_BANK_NAME`, `TRANSFER_ACCOUNT_NAME`, `TRANSFER_ACCOUNT_NUMBER`, `TRANSFER_IBAN`, `TRANSFER_INSTAPAY`, `TRANSFER_INSTRUCTIONS`, `TRANSFER_INSTRUCTIONS_AR` | Bank transfer / InstaPay. **The option stays hidden until every field is a real value.** They can also be edited later in the admin, where they win over the environment. |
| `SEED_CATALOGUE` | `1` (default). Fills an empty catalogue on first run. Set `0` for a shop that starts empty on purpose. |

`RECEIPT_UPLOAD_DIR` is no longer used: receipts live in the database.

---

## First deploy, in order

1. **Neon**: create a project (region `eu-central-1`, Frankfurt, pairs with
   Vercel's `fra1`). Copy the connection string.
2. **GitHub**: push this folder to a repository. `.gitignore` keeps `.env`,
   `instance/`, `.venv/` and `public/` out.
3. **Vercel**: Add New → Project → import the repository. Framework preset
   should read **Flask**. Add the environment variables above.
4. Deploy. The build log ends with `build: public/static holds 46 files`.
5. Open `https://<project>.vercel.app/healthz` → `{"status":"ok"}`.
6. Open the site once: that first request creates the tables, seeds the 15 books
   and 18 reviews, and creates the admin account.
7. Sign in at `/account/login` with `ADMIN_EMAIL` / `ADMIN_PASSWORD`. `/admin` is
   the dashboard, `/admin/transfer` is where the bank details are edited.
8. Place one real test order with a transfer receipt and open that receipt from
   the admin dashboard. That proves the whole round trip.

## What behaves differently on Vercel

- **Cold starts.** After a quiet spell the next request starts a fresh instance:
  importing the app plus the database check takes about a second before the page
  renders. Warm instances answer immediately, and one instance serves
  concurrent requests.
- **No writable disk.** Everything stateful is in Postgres, by design. Anything
  that tried to write a file would fail; nothing does.
- **Request body 4.5 MB.** The receipt limit defaults to 4 MB here, and an
  oversized photo is re-encoded in the browser before upload. A file far over
  the cap is refused by Vercel itself with `413 FUNCTION_PAYLOAD_TOO_LARGE`
  rather than by the shop's own friendly message.
- **Response body 4.5 MB.** Every page and every receipt served is far below it.
- **No background threads after the response.** Order emails are sent inline.
- **Static files** are served from `public/`, copied from `app/static` during the
  build by `build_vercel.py`. If that copy ever fails, Flask serves `/static`
  itself, so the site keeps working.
- **No custom domain** on the free plan beyond `*.vercel.app`; adding one is a
  DNS change in Vercel, not a code change.

## Everyday maintenance

- Change a CSS/JS/font/cover file: edit it in `app/static` (the only source of
  truth), commit, deploy. The build refreshes `public/static`.
- Locally: `python build_vercel.py` after changing static files, then
  `python run.py`.
- Catalogue, orders, reviews, transfer details: the admin. A deploy never
  overwrites them; the seeder only fills an empty database.
- Backup: Neon keeps a short restore window on the free plan;
  `pg_dump "$DATABASE_URL" > backup.sql` before any big change.
