# Chapter & Quill

**An academic bookshop for Cairo.** Curated academic texts, references and the books that stay with you after the semester ends — fifteen titles across seven departments, priced in EGP, delivered across Egypt.

**Live store: [chapter-and-quill-kappa.vercel.app](https://chapter-and-quill-kappa.vercel.app)**

![Python 3.12](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![Flask](https://img.shields.io/badge/Flask-3-000000?logo=flask&logoColor=white)
![PostgreSQL on Neon](https://img.shields.io/badge/PostgreSQL-Neon-00E599?logo=postgresql&logoColor=white)
![Vercel](https://img.shields.io/badge/Deploys%20on-Vercel-000000?logo=vercel&logoColor=white)

![The home page: an open book beside the shop's headline](docs/home.png)

## The shop

A single-store bookshop, not a marketplace. Every title is chosen one shelf at a time, the departments are the ones a Cairo student actually shops in, and the checkout speaks the customer's language: Cash on Delivery, or a bank transfer with the receipt uploaded at checkout.

![The catalogue: department rail, search and the book grid](docs/catalogue.png)

## Two languages, one storefront

The whole shop runs in English and Arabic, switched from the header (`/lang/ar`).

- Arabic renders right-to-left from the document root: navigation, cards, forms and tables all mirror.
- Typography changes with the language: a Naskh face for Arabic display type and an Arabic sans for body text, against the Latin serif of the English shop.
- Money moves to the other side of the number (`EGP 1,450.00` / `1,450.00 ج.م`), and counts follow Arabic plural rules instead of appending an "s".
- Departments, book titles and authors are translated, and the reading spread mirrors with the page direction.

![The same home page in Arabic, mirrored right-to-left](docs/home-ar.png)

## Search that forgives

Title, author, ISBN and publisher search, plus department, price range and in-stock filters, sorting and pagination. The matcher normalises Arabic before it compares: alef, ya and ta-marbuta variants, tashkeel and tatweel, Arabic-Indic digits and a leading "ال" all fold together, and near-misses fall back to a similarity score, so a half-remembered spelling still finds the book.

## The motion work

Motion is part of the shop's character, and none of it is load-bearing — every piece degrades to a still page.

- The hero cover opens once, after the type settles, then follows the pointer in 3D.
- Adding a book sends its cover flying into the bag; the clicked cover carries into the book page through a view transition.
- **Look inside** turns a real two-page spread, page by page, mirrored for Arabic, and becomes one page at a time on a phone.
- GSAP with ScrollTrigger drives the reveals; Lenis provides smooth scrolling on the same frame loop rather than a second one.
- Four [React Bits](https://github.com/DavidHDev/react-bits) components are ported to plain JS (BlurText, LightRays, CountUp, StarBorder) — there is no React build step here.
- `prefers-reduced-motion: reduce` turns all of it off: native scrolling, no reveals, final numbers straight away.

![Look inside: a two-page spread from the book](docs/look-inside.png)

## Checkout that survives a real shop

- Guest checkout or account checkout. Guest carts live in the session; a signed-in cart lives in the database, so it follows the customer to another device.
- Cash on Delivery is the default, confirmed explicitly at checkout.
- **Bank transfer / InstaPay with a receipt**: the order is parked as *Awaiting transfer review*, the customer attaches a photo or PDF, and nothing is confirmed until a human approves it in the admin. A rejection carries a reason and a form to send a different receipt, which puts the order back in review.
- Receipts are checked by their bytes, not their filename — JPEG, PNG, WebP and PDF only — stored with generated names and owner-only permissions, and served only to the admin or to the browser that proved it owns that order.
- Delivery is priced per governorate. Checkout previews the configured rate and refuses to place an order for a governorate with no courier rate, rather than quietly applying a flat fee. Free delivery over EGP 1,500.
- Prices and stock are re-read from the database at submit; the order, its lines and the stock decrement commit in one transaction, with conditional updates so two shoppers cannot take the same last copy.
- Order tracking by order number plus phone for guests, a My Orders page for accounts, and a signed one-year tracking link in every order email so nobody retypes a phone number.

![A book page: cover, price, stock, and the Look inside control](docs/book-page.png)

## The back office

`/admin` is the shop's own dashboard, not a database client.

- Orders, revenue, units sold and the last fourteen days as a chart, with low stock, pending transfers, best sellers and the latest reviews alongside.
- Order status changes, which also send the customer their update email.
- Book create, edit and delete, with the price, stock, department and cover validated server-side. A book that appears in order history cannot be hard-deleted; set its stock to zero to pull it from sale instead.
- Transfer settings (bank name, account, IBAN, InstaPay handle, instructions in both languages), editable here and taking precedence over the environment.
- Receipt review: open the uploaded file, approve, or reject with a reason.
- Review moderation, and reading lists — curated sets, usually a course syllabus, that a student can put in the bag in one tap.

## Data

Postgres on Neon in the deploy, SQLite for local work. Everything a customer needs is in the database: catalogue, accounts, carts, wishlist, orders, settings and the receipt images themselves. Nothing important is left on the function's disk, so a cold start or a fresh deploy loses nothing. The schema prepares itself on the first request — tables, additive columns, catalogue and the admin account, all idempotent — and an advisory lock keeps two instances from colliding while it does.

## Stack

| Layer | What it uses |
| --- | --- |
| Runtime | Python 3.12, Flask 3, a plain WSGI entrypoint in `wsgi.py` |
| Data | SQLAlchemy + Flask-SQLAlchemy, PostgreSQL (Neon) in production, psycopg2 |
| Accounts | Flask-Login, Werkzeug password hashing, CSRF protection on every form (Flask-WTF) |
| Views | Jinja2 templates, Bootstrap 5.3.3 vendored in both LTR and RTL builds |
| Motion | GSAP, ScrollTrigger, Lenis and the React Bits ports, vendored in `app/static` |
| Uploads | Pillow, for re-encoding an oversized receipt photo before it is stored |
| Hosting | Vercel: one Python function for every page, static assets from the CDN, Neon for the database |

Every font, stylesheet and script is served from this repository. There is no CDN link and no build step for the front end, so the shop renders the same with the network half-down.

## Run it locally

```bash
git clone https://github.com/MariamSafaey/chapter-and-quill.git
cd chapter-and-quill

python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt

cp .env.example .env               # then set SECRET_KEY, ADMIN_EMAIL, ADMIN_PASSWORD
python bootstrap.py                # tables, catalogue, admin account
python run.py                      # http://127.0.0.1:5000
```

No Postgres needed to look around: with `DATABASE_URL` unset it uses SQLite in `instance/`. Sign in at `/account/login` with the `ADMIN_EMAIL` / `ADMIN_PASSWORD` you set, and `/admin` is the dashboard.

## Deploy: Vercel + Neon

The deployed shape is one Python function plus the CDN, backed by Neon Postgres.

1. **Neon** — create a project in `eu-central-1` (Frankfurt, which pairs with Vercel's `fra1`) and copy the connection string.
2. **Vercel** — Add New → Project, import this repository. The framework preset should read **Flask**; `vercel.json` carries the build command and the function settings.
3. Add the environment variables: `DATABASE_URL` (with `?sslmode=require`), `SECRET_KEY`, `ADMIN_EMAIL`, `ADMIN_PASSWORD`, `APP_ENV=production`, `TRUST_PROXY=1`, `PUBLIC_BASE_URL`, and the shipping and contact values.
4. Deploy, then open `/healthz` — it answers `{"status":"ok"}`.
5. Open the site once: that first request creates the tables, seeds the catalogue and the admin account.

`build_vercel.py` copies `app/static` into `public/` at build time so the CDN serves the fonts, CSS, covers and scripts without waking the function; `app/static` stays the only source of truth. If that copy ever fails, Flask serves `/static` itself and the shop keeps working.

**DEPLOY.md** has the full variable list, the Neon/Vercel specifics, what behaves differently on a serverless function (cold starts, the 4.5 MB request cap, inline email) and the everyday maintenance steps.

## Order email

Two emails go out on their own — the confirmation when an order is placed and an update when the admin changes its status — plus a copy of every new order to the owner. They are table-based HTML with inline CSS and no external images, written in the language the customer was shopping in, each with a plain-text fallback. Any SMTP relay works; with `SMTP_HOST` empty the shop runs and simply sends nothing. A mail failure is logged and never fails an order.

## Configuration worth knowing

All of it lives in environment variables; `.env.example` lists every one with a comment.

| Variable | Why it matters |
| --- | --- |
| `SHIPPING_RATES_JSON` | Courier price per governorate, e.g. `{"Cairo": 50, "Giza": 45}`. Orders are blocked for a governorate that is missing here. |
| `FREE_SHIPPING_THRESHOLD` | Subtotal above which delivery is free (EGP, default 1500). |
| `CONTACT_EMAIL`, `CONTACT_PHONE`, `CONTACT_ADDRESS` | Shown in the footer and used as reply-to. Empty rows are hidden, so no placeholder ever appears. |
| `TRANSFER_*` | Bank name, account, IBAN, InstaPay handle and the instructions in both languages. The method stays hidden until these are real values. |
| `SMTP_*`, `STORE_EMAIL` | The order email relay and the owner's copy. |
| `RECEIPT_MAX_MB` | Receipt size cap; 4 MB by default on Vercel, whose own body limit is 4.5 MB. |

## Before it takes real orders

Code is done; these are the owner's actions.

- Replace the sample `SHIPPING_RATES_JSON` with the courier's verified price for all 27 governorates, plus any remote-area surcharge.
- Have the privacy and returns policies reviewed for Egyptian law, and set a real return window and process.
- Fill in the contact details and the bank transfer details, or clear the transfer variables to hide the method.
- Put rate limiting in front of login, registration and order tracking.
- Place one real transfer order end to end and open its receipt from the admin dashboard.

## Repository

```
app/               the Flask application
  routes.py        storefront: home, catalogue, book, cart, checkout, tracking
  admin.py         back office
  auth.py          registration and sign-in
  lists.py         reading lists
  search.py        forgiving catalogue search
  i18n.py          language switching, RTL, counts and money
  arabic.py        Arabic interface strings and catalogue translations
  receipts.py      transfer receipt validation and storage
  mailer.py        order email
  models.py        SQLAlchemy models
  schema.py        idempotent schema preparation
  static/          fonts, CSS, JS, covers — vendored, no CDN
  templates/       Jinja2 templates
api/index.py       the same app as a file-based Vercel function
wsgi.py            the entrypoint Vercel loads
build_vercel.py    copies app/static into public/ at build time
docs/              the screenshots in this README
```

`seed_demo.py` and `seed_reviews.py` fill a demo catalogue and reviews for local work; `bootstrap.py` prepares a database and the admin account.
