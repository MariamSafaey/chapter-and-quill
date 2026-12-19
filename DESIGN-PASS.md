# Design pass: what changed, and where

A visual pass over the build `chapter-quill-status-receipt-fixes`, made after the ten design
personas in the agency-agents repo reviewed it. The eight earlier fixes are untouched.

## Files touched

- `app/static/design-pass.css` (new): loaded after `style.css`. Adds a spacing scale, the bag,
  catalogue, checkout, tracking and admin refinements. No rule in `style.css` is deleted.
- `app/templates/base.html`: loads the new stylesheet, adds `og:image` and the current-page
  state on the nav.
- `app/templates/_macros.html`: the product card. Two-line title clamp, aligned foot, honest
  out-of-stock, and prices through `money_cur()`.
- `app/templates/cart.html`: rebuilt. One line per title, stepper, line total, labelled Remove,
  a summary with three assurances, and an empty bag that still shows product.
- `app/templates/books.html`: a labelled filter panel, department counts, a real empty state.
- `app/templates/checkout.html`: three numbered steps, two-up fields, payment as cards, a
  summary with covers and quantities. Same field names and same server logic.
- `app/templates/track_order.html`: the lookup form beside the three questions customers ask.
- `app/templates/book_detail.html`: `og:image` from the book's cover, prices via `money_cur()`.
- `app/templates/_drawer_items.html`, `app/templates/admin.html`: prices via `money_cur()`,
  status chips carry their state.
- `app/routes.py`: `POST /cart/line/<id>` (one line at a time, reuses the drawer's
  `_apply_quantity`), category counts for the catalogue, three covers for the empty bag.
- `app/translations/ar.json`: 36 new strings, so the new copy is Arabic too.
- `app/static/og/og-default.png` (new): the 1200 x 630 share card.

## Why `/cart/line/<id>` exists

The old `POST /cart/update` reads every quantity field in one form and deletes any line whose
field is missing. A per-line stepper posting one field would empty the rest of the bag, so the
stepper gets its own route that touches exactly one row. `/cart/update` still exists and still
works for the update-all form.

## Run it

    pip install -r requirements.txt
    cp .env.example .env      # set SECRET_KEY, ADMIN_EMAIL, ADMIN_PASSWORD
    python seed_demo.py
    python run.py

The database is not included; `seed_demo.py` and `seed_reviews.py` build the demo store.

## Second pass: no white frame between pages, and a save that works

### No white frame on navigation
Every link on this site is a full page load, and the document had no background of its own
until the stylesheets arrived. Whatever the browser paints at that moment was therefore white.

- `app/templates/base.html` now sets the canvas in the document itself, before any stylesheet:
  `html { background: #f6f1e6; color-scheme: light }` inline in the head, and the same colour on
  the `<html>` tag. The first paint is paper, in both directions.
- Speculation rules prefetch the catalogue, book pages, policies and tracking on hover, so the
  next page is already fetched when the click lands. Only read-only content pages are listed;
  nothing that changes state (`/lang/...`, the cart, the admin) is ever prefetched.

### Admin: saving an existing title failed
`save_book` rejected any cover that did not start with `http://` or `https://`, so saving a
seeded book (whose cover is `/static/covers/....jpg`) raised "invalid cover URL" and rolled the
whole edit back. The form field was also `type="url"`, which the browser refuses to submit for a
relative path before the request is even made.

- `app/admin.py`: a cover may now be an absolute http(s) URL or a site-relative path starting
  with a single `/`. Protocol-relative `//host` is still rejected, as is whitespace.
- `app/templates/book_form.html`: the cover field is a text input again, so the browser does not
  block a relative path. Existing covers are left exactly as they are.

Proof for both is in the delivery folder, not in this zip.
