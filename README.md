# Chapter & Quill — customer-readiness upgrade

A single-store academic bookstore built with Flask, SQLAlchemy, Flask-Login and Flask-WTF. SQLite by default for local work, Postgres in a deploy (see **DEPLOY.md** for the Vercel + Neon steps: what Vercel runs, and every environment variable). The storefront keeps the classic editorial design and supports Cash on Delivery and bank transfer.

## Features
- Homepage, catalogue, search by title/author/ISBN, department filtering, price sorting, and 12-book pagination.
- Book detail pages, session cart for guests, database-backed cart for signed-in customers, and wishlist.
- Guest checkout or account checkout. Account carts, wishlist, and order history are available after signing in on another device.
- Egyptian governorate selection with datalist suggestions and server-side fuzzy matching for common spelling variants.
- Governorate-specific delivery fee configuration. Checkout blocks orders when the selected governorate has no configured courier rate; it never silently applies a flat fallback.
- Explicit Cash on Delivery payment confirmation at checkout.
- Order number + phone lookup for guest and account orders; account-only My Orders page.
- Admin dashboard, order status updates, book creation/editing/deletion, and protection of books referenced by historical orders.
- CSRF protection on POST requests, server-side validation, conditional stock updates, and a single database transaction for order + stock + order-line creation.
- Privacy, returns/exchanges, and contact pages. These contain launch-review reminders and must be finalized by the store owner.
- No Google Fonts CDN dependency. Typography falls back to local system serif/sans-serif fonts.

## Run locally
1. Create and activate a virtual environment.
2. Install: `pip install -r requirements.txt`
3. Copy `.env.example` to `.env`.
4. Set a long random `SECRET_KEY`, `ADMIN_EMAIL`, and a strong `ADMIN_PASSWORD`.
5. Configure delivery fees and real contact details (see below).
6. Run `python bootstrap.py` once to create the tables, the catalogue and the admin account.
7. Run `python run.py` and open `http://127.0.0.1:5000`.

To run it the way the host does (Postgres, no debug): set `DATABASE_URL`, `APP_ENV=production` and a real `SECRET_KEY`, then `python bootstrap.py && python -c "from wsgi import app; app.run(port=5000)"`, or simply import `wsgi.app`. On Vercel there is no start command at all: `wsgi.py` is the entrypoint Vercel loads and the database prepares itself on the first request. DEPLOY.md has the full list.

## Delivery configuration — required before launch
`SHIPPING_RATES_JSON` accepts a JSON object whose keys are the canonical English governorate names shown at checkout and whose values are courier fees in EGP. Example shape (replace values with your courier's actual quote):

```env
SHIPPING_RATES_JSON={"Cairo":0,"Giza":0,"Assiut":0}
```

The zeroes above are schema examples, not real shipping prices. The checkout dynamically previews the configured rate and blocks order placement if the selected governorate has no configured rate. Verify all 27 governorate prices and any remote-area surcharges with the courier. The customer can select a governorate from suggestions or type a name; the server normalizes common variants and rejects unrecognized locations.

## Contact and policy configuration
Set `CONTACT_EMAIL`, `CONTACT_PHONE`, and `CONTACT_ADDRESS` in `.env`. The policy pages are starter wording, not legal advice. Before launch, have the privacy policy and returns/exchange policy reviewed for applicable Egyptian law, define a specific return window and process, and replace every owner-action reminder.

## Order emails
Two emails go out on their own: a confirmation the moment an order is placed, and an update whenever the admin changes an order's status. The owner also gets a copy of every new order. They are table-based HTML with inline CSS, no external fonts and no external images, in Arabic (RTL) or English following the language the customer was shopping in, each with a plain-text fallback.

Any SMTP relay works (Resend, Postmark, Amazon SES, Mailgun, Brevo, a Gmail app password, a local Postfix). Only environment variables change:

```env
SMTP_HOST=smtp.resend.com
SMTP_PORT=587
SMTP_SECURITY=starttls        # starttls | ssl | none
SMTP_USER=resend
SMTP_PASSWORD=re_xxxxxxxxxxxx
SMTP_FROM=orders@yourdomain.com
SMTP_FROM_NAME=Chapter & Quill
STORE_EMAIL=owner@yourdomain.com
PUBLIC_BASE_URL=https://yourdomain.com
```

To go live: verify the sending domain with the provider (SPF and DKIM DNS records), set the values above, and place one test order. With `SMTP_HOST` empty the store behaves exactly as before and logs that it skipped email.

How it behaves:
- A mail failure is logged and never fails an order: the order and stock are committed before any mail is attempted, and every send is wrapped.
- Mail is sent from a background thread (`MAIL_ASYNC=1`), so a slow relay cannot delay the checkout response. Set `MAIL_ASYNC=0` when testing, if you want the send finished before the response returns.
- Guest orders need an email address to get a confirmation, so checkout has an optional email field. Without one the owner is still notified and the customer keeps the order number.
- The tracking link in every email is signed (itsdangerous, valid a year): the customer does not retype their phone number, and nobody can guess another customer's order.
- `REPLY_TO` defaults to `CONTACT_EMAIL`; the owner copy replies to the customer.
- Times in the email use `STORE_TIMEZONE` (default `Africa/Cairo`); orders are stored in UTC.

To see exactly what is sent, without a provider:

```bash
python tools/mail_sink.py --port 2525 --out /tmp/maildrop
# then run the store with:
#   SMTP_HOST=127.0.0.1 SMTP_PORT=2525 SMTP_SECURITY=none MAIL_ASYNC=0
```

Every message lands in `/tmp/maildrop` as a `.eml` you can open in a mail client.

## Bank transfer with a receipt
Cash on delivery stays the default. A second method, "Bank transfer / InstaPay", appears at checkout when its account details are configured. The shopper transfers the total, attaches a photo or PDF of the receipt, and the order waits for a human to check it.

Configuration, all environment variables:

```env
TRANSFER_ENABLED=1
TRANSFER_BANK_NAME=Commercial International Bank
TRANSFER_ACCOUNT_NAME=Chapter & Quill
TRANSFER_ACCOUNT_NUMBER=1000 1234 5678 9012
TRANSFER_IBAN=EG38 0019 0005 0000 0000 2631 0002 2
TRANSFER_INSTAPAY=chapterandquill@instapay
TRANSFER_INSTRUCTIONS=Put your order number in the transfer note.
TRANSFER_INSTRUCTIONS_AR=اكتب رقم الطلب في خانة الملاحظات.
RECEIPT_MAX_MB=8
RECEIPT_UPLOAD_DIR=
```

Only the lines that are filled in appear on the checkout page, and clearing them all hides the method entirely.

The flow:
- Checkout sets the order to "Awaiting transfer review" and stores the receipt against it. The shopper is not told the order is confirmed, and no confirmation email goes to them yet. The store owner gets the new-order notification with a line saying a receipt is waiting.
- The admin dashboard shows the receipt link, an "Approve transfer" button and a "Reject" button that asks for a reason.
- Approving confirms the order and sends the customer the normal confirmation email. Rejecting stores the reason, and the customer sees it on the tracking page with a form to send a different receipt, which puts the order back in review.

Receipts are handled carefully:
- the file type is decided from the bytes, not from the filename or the browser's Content-Type; only JPEG, PNG, WebP and PDF are accepted;
- the stored filename is generated by the app (the customer's filename is kept only as a label), files are written with owner-only permissions outside every served directory, and the request body is capped by `MAX_CONTENT_LENGTH` on top of the per-file limit;
- a receipt is served only to the admin, or to the browser that proved it owns that order (the track-order lookup or the signed link in the order email); anyone else gets a 404, so the URL cannot be probed;
- responses carry `X-Content-Type-Options: nosniff` and a sandbox CSP, so an uploaded file is never rendered as a page.

## Sessions and cross-device behavior
- Flask sessions are signed and use a 30-day permanent lifetime after account login; the remember cookie is enabled.
- A browser session cannot be copied automatically to a different device. Customers should sign in on the second device.
- Signed-in carts are stored in the database and therefore follow the account across devices. Guest carts remain in that browser; guests can retrieve an order from any device using both order number and matching phone number.
- Set `COOKIE_SECURE=1` only behind HTTPS in production. Use a strong secret key and HTTPS.

## Data integrity and security notes
- Flask-WTF CSRFProtect validates every unsafe request. All POST forms include CSRF tokens.
- Checkout ignores any client-submitted prices/totals and re-reads book prices and stock from the database.
- Inventory decrement uses conditional SQL updates inside the same transaction as order and order-item creation. Any failed stock update rolls the entire transaction back.
- Admin book price, stock, category, and cover URL are validated server-side.
- Books referenced by historical order items cannot be hard-deleted; set stock to zero to remove them from sale while preserving order history.
- The phone + order-number tracker is not SMS verification. Keep rate limiting enabled at the reverse proxy/application layer before public launch.

## Database migration
`app/schema.py` creates missing tables and applies the additive columns added after the first release (`order.user_id`, `order.email`, `order.lang`, `payment_receipt.data`). It runs at startup and in `bootstrap.py`, takes a Postgres advisory lock so several workers starting at once cannot collide, and never rebuilds an existing table destructively. Back up the database before deploying (on Neon, a branch or `pg_dump`); for larger changes, move to Flask-Migrate/Alembic.

## Where data lives
- The database (SQLite locally, Postgres in a deploy) holds the catalogue, accounts, carts, orders, settings and the transfer receipts themselves (`payment_receipt.data`, a bytea column). Nothing a customer needs survives only on the server's disk, so a host that wipes its filesystem on deploy loses nothing.
- `instance/` is local state only: the SQLite file. A deploy does not need it.
- `public/static` is generated from `app/static` by `build_vercel.py` at deploy time, so Vercel's CDN serves the fonts, CSS, JS and covers without waking the Python function. `app/static` stays the only source of truth; if the copy is missing, Flask serves `/static` itself.
- `RECEIPT_UPLOAD_DIR` is read only for receipts uploaded before the bytes moved into the database.

## External assets
Every asset is served from the project: fonts (11 subset woff2 files), Bootstrap 5.3.3 CSS in both LTR and RTL builds, Bootstrap's JS bundle, Chart.js, GSAP, ScrollTrigger and Lenis all live in `app/static/`. There are no CDN links, so the store renders the same with the network off.

## Launch checklist (owner actions, not code)

The policy pages no longer carry build notes, so the owner actions live here instead:

- Privacy policy: have it reviewed for applicable Egyptian data-protection requirements and add the store's legal business identity.
- Returns and exchanges: set a specific return window, the eligible conditions, who pays return shipping, and the refund process.
- Contact page: set `CONTACT_EMAIL`, `CONTACT_PHONE` and `CONTACT_ADDRESS`. Rows with no value are hidden, so the page never shows a placeholder.
- Delivery: replace the sample `SHIPPING_RATES_JSON` values with the courier's verified price for all 27 governorates, plus any remote-area surcharge.
- Bank transfer: fill the `TRANSFER_*` values, or clear them all to hide the method at checkout.

## Production checklist — not yet a certified production release
- Replace every sample/temporary shipping price with verified courier rates for all governorates.
- Complete legal policy wording and contact details.
- HTTPS, a production WSGI server (gunicorn, already wired in `wsgi.py` and `render.yaml`), secure secrets, database backups, monitoring, and error logging. `APP_ENV=production` enforces the parts of this that code can enforce: it refuses to start without a real `SECRET_KEY`, and it sets secure cookies and the https scheme.
- Add rate limiting for login, registration, and order tracking; consider SMS verification for high-risk changes.
- Test guest checkout, account checkout, CSRF rejection, low-stock race conditions, cart sync across devices, admin CRUD, and all policy/contact pages in a real browser.
- Review delivery cancellation/return stock rules and refund process.

This package is an implementation upgrade, not a claim of legal, security, or end-to-end production certification. Runtime/browser tests require installing the listed dependencies and running the app in a configured environment.

## Motion layer
- **GSAP + ScrollTrigger** drive all animation; **Lenis** provides smooth scrolling and is driven by GSAP's ticker (`gsap.ticker.add(t => lenis.raf(t * 1000))`, `lagSmoothing(0)`), so both share one frame loop.
- Libraries are vendored in `app/static/vendor/` (no CDN needed): `gsap.min.js`, `ScrollTrigger.min.js`, `lenis.min.js`, `lenis.css`.
- `app/static/js/reactbits.js` holds vanilla-JS ports of [React Bits](https://github.com/DavidHDev/react-bits) components (MIT + Commons Clause): **BlurText** (home title), **LightRays** (hero background, tinted with `--wine`), **CountUp** (admin stat numbers) and **StarBorder** (hero button). The site has no React build step, so they are ports rather than the React components.
- `app/static/motion.js` wires everything together. Opt-in hooks in templates: `data-light-rays`, `data-star-border`, `data-countup`.
- `prefers-reduced-motion: reduce` disables all of it: native scrolling, no reveals, final numbers shown immediately, Light Rays drawn as one still frame.
