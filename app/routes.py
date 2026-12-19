from decimal import Decimal
from uuid import uuid4
import io
import os
import re
from difflib import get_close_matches
from flask import (Blueprint, render_template, request, redirect, url_for, session, flash,
                   abort, current_app, jsonify, send_file)
from flask_login import current_user, login_required
from sqlalchemy import update
from app import db
from app.i18n import init_i18n
from app.mailer import notify_order, track_token_valid
from app.models import (Book, Category, Order, OrderItem, WishlistItem, CartItem, Review,
                        PaymentReceipt, COMPLETED_ORDER_STATUSES)
from app import receipts as receipt_files
from app.transfer import LABEL as TRANSFER_LABEL, STATUS_AWAITING, enabled as transfer_enabled
from app.shop import cart_items, rating_map, review_summary, free_shipping_threshold

main_bp = Blueprint("main", __name__)
init_i18n(main_bp)


def wants_json():
    return (request.headers.get("X-Requested-With") == "fetch"
            or "application/json" in (request.headers.get("Accept") or ""))


def resolve_governorate(value):
    raw = (value or "").strip()
    if not raw or len(raw) > 80:
        return None
    choices = current_app.config["GOVERNORATES"]
    normalized = re.sub(r"[^a-z]", "", raw.lower())
    mapping = {re.sub(r"[^a-z]", "", item.lower()): item for item in choices}
    aliases = {"asyut": "Assiut", "assiout": "Assiut", "qalyubiya": "Qalyubia",
               "qaliubiya": "Qalyubia", "benisuef": "Beni Suef", "fayoum": "Faiyum",
               "elfayoum": "Faiyum", "kafrelsheikh": "Kafr El Sheikh", "redsea": "Red Sea"}
    alias_key = re.sub(r"[^a-z]", "", raw.lower())
    if alias_key in aliases:
        return aliases[alias_key]
    if normalized in mapping:
        return mapping[normalized]
    match = get_close_matches(normalized, list(mapping), n=1, cutoff=0.78)
    return mapping[match[0]] if match else None


def normalize_phone(value):
    digits = re.sub(r"\D", "", value or "")
    if digits.startswith("0020") and len(digits) == 14:
        return "0" + digits[4:]
    if digits.startswith("20") and len(digits) == 12:
        return "0" + digits[2:]
    return digits


@main_bp.route("/")
def home():
    featured = Book.query.order_by(Book.created_at.desc()).limit(8).all()
    categories = Category.query.order_by(Category.name).all()
    bestsellers = (Book.query.filter(Book.stock > 0).order_by(Book.price.desc()).limit(4).all())
    found = {b.id: b for b in Book.query.filter(Book.id.in_(session.get("recent", [])))}
    recent = [found[i] for i in session.get("recent", []) if i in found][:4]
    ratings = rating_map([book.id for book in featured + bestsellers + recent])
    newest = Book.query.order_by(Book.id.desc()).first()
    return render_template("home.html", featured=featured, categories=categories,
                           bestsellers=bestsellers, ratings=ratings, newest=newest, recent=recent,
                           catalogue_size=Book.query.count())


@main_bp.route("/books")
def books():
    q = request.args.get("q", "").strip()
    category_id = request.args.get("category", type=int)
    sort = request.args.get("sort", "title")
    min_price = request.args.get("min", type=float)
    max_price = request.args.get("max", type=float)
    in_stock = request.args.get("stock") == "1"
    query = Book.query
    if min_price is not None:
        query = query.filter(Book.price >= min_price)
    if max_price is not None:
        query = query.filter(Book.price <= max_price)
    if in_stock:
        query = query.filter(Book.stock > 0)
    if q:
        from app.search import search_books
        found = [b.id for b in search_books(q)]
        query = query.filter(Book.id.in_(found))
        if "sort" not in request.args and found:
            sort = "relevance"
            query = query.order_by(db.case({bid: i for i, bid in enumerate(found)}, value=Book.id))
    if category_id:
        query = query.filter_by(category_id=category_id)
    if sort == "price_asc":
        query = query.order_by(Book.price.asc(), Book.title.asc())
    elif sort == "price_desc":
        query = query.order_by(Book.price.desc(), Book.title.asc())
    elif sort == "newest":
        query = query.order_by(Book.created_at.desc(), Book.id.desc())
    else:
        query = query.order_by(Book.title.asc())
    page = request.args.get("page", 1, type=int)
    pagination = query.paginate(page=max(page, 1), per_page=12, error_out=False)
    ratings = rating_map([book.id for book in pagination.items])
    category_counts = dict(db.session.query(Book.category_id, db.func.count(Book.id)).group_by(Book.category_id).all())
    return render_template("books.html", books=pagination.items, pagination=pagination,
                           categories=Category.query.order_by(Category.name).all(), q=q,
                           selected_category=category_id, sort=sort, ratings=ratings,
                           category_counts=category_counts,
                           min_price=min_price, max_price=max_price, in_stock=in_stock,
                           filters={k: v for k, v in request.args.items() if k != "page"})


@main_bp.route("/book/<int:book_id>")
def book_detail(book_id):
    book = Book.query.get_or_404(book_id)
    seen = [i for i in session.get("recent", []) if i != book.id]
    session["recent"] = [book.id] + seen[:4]
    in_wishlist = False
    already_reviewed = False
    if current_user.is_authenticated:
        in_wishlist = WishlistItem.query.filter_by(user_id=current_user.id, book_id=book.id).first() is not None
        already_reviewed = Review.query.filter_by(book_id=book.id, user_id=current_user.id).first() is not None
    reviews = (Review.query.filter_by(book_id=book.id, is_approved=True)
               .order_by(Review.created_at.desc()).all())
    # "Verified purchase" means this exact account has a delivered order that
    # contained this book. A review with no account behind it is never verified.
    verified_user_ids = {
        user_id for (user_id,) in
        db.session.query(Order.user_id)
        .join(OrderItem, OrderItem.order_id == Order.id)
        .filter(Order.user_id.isnot(None),
                Order.status.in_(COMPLETED_ORDER_STATUSES),
                OrderItem.book_id == book.id)
        .distinct()
    }
    related = (Book.query.filter(Book.category_id == book.category_id, Book.id != book.id, Book.stock > 0)
               .order_by(Book.title).limit(3).all())
    return render_template("book_detail.html", book=book, in_wishlist=in_wishlist,
                           reviews=reviews, summary=review_summary(book.id),
                           verified_user_ids=verified_user_ids,
                           already_reviewed=already_reviewed, related=related,
                           ratings=rating_map([b.id for b in related]))


@main_bp.post("/cart/add/<int:book_id>")
def add_to_cart(book_id):
    book = Book.query.get_or_404(book_id)
    if book.stock < 1:
        if wants_json():
            from app.api import cart_payload
            return jsonify(cart_payload({"ok": False, "message": "This title is out of stock."})), 409
        flash("This title is currently out of stock.", "warning")
        return redirect(url_for("main.book_detail", book_id=book.id))
    if current_user.is_authenticated:
        row = CartItem.query.filter_by(user_id=current_user.id, book_id=book.id).first()
        if row:
            row.quantity = min(row.quantity + 1, book.stock)
        else:
            db.session.add(CartItem(user_id=current_user.id, book_id=book.id, quantity=1))
        db.session.commit()
    else:
        cart = session.get("cart", {})
        current = int(cart.get(str(book_id), 0))
        cart[str(book_id)] = min(current + 1, book.stock)
        session["cart"] = cart
    if wants_json():
        from app.api import cart_payload
        return jsonify(cart_payload({"message": f"{book.title} added to your bag."}))
    flash("Added to your book bag.", "success")
    return redirect(request.referrer or url_for("main.books"))


@main_bp.route("/cart")
def cart():
    items, subtotal = cart_items()
    picks = Book.query.filter(Book.stock > 0).order_by(Book.created_at.desc()).limit(3).all()
    return render_template("cart.html", items=items, subtotal=subtotal, picks=picks)


@main_bp.post("/cart/line/<int:book_id>")
def cart_line(book_id):
    """One bag line at a time: the stepper and the remove button both land here.

    Deliberately not the update-all form: that one deletes every line whose
    quantity field is missing, which a per-line form would trigger.
    """
    from app.api import _apply_quantity
    book = db.session.get(Book, book_id)
    if book is None:
        abort(404)
    action = (request.form.get("action") or "set").lower()
    if action not in {"inc", "dec", "set", "remove"}:
        abort(400)
    _apply_quantity(book, action, request.form.get("qty", type=int) or 1)
    return redirect(url_for("main.cart"))


@main_bp.post("/cart/update")
def update_cart():
    if current_user.is_authenticated:
        rows = CartItem.query.filter_by(user_id=current_user.id).all()
        for row in rows:
            qty = request.form.get(f"qty_{row.book_id}", type=int)
            if qty is None or qty <= 0 or not row.book or row.book.stock <= 0:
                db.session.delete(row)
            else:
                row.quantity = min(qty, row.book.stock)
        db.session.commit()
    else:
        cart = session.get("cart", {})
        for key in list(cart):
            try:
                book = db.session.get(Book, int(key))
                qty = request.form.get(f"qty_{key}", type=int)
            except (TypeError, ValueError):
                book, qty = None, None
            if qty is None or qty <= 0 or not book or book.stock <= 0:
                cart.pop(key, None)
            else:
                cart[key] = min(qty, book.stock)
        session["cart"] = cart
    return redirect(url_for("main.cart"))


@main_bp.post("/cart/remove/<int:book_id>")
def remove_from_cart(book_id):
    """Take one title out of the bag and leave the rest alone."""
    if current_user.is_authenticated:
        row = CartItem.query.filter_by(user_id=current_user.id, book_id=book_id).first()
        if row:
            db.session.delete(row)
            db.session.commit()
    else:
        cart = session.get("cart", {})
        cart.pop(str(book_id), None)
        session["cart"] = cart
    return redirect(url_for("main.cart"))


@main_bp.route("/checkout", methods=["GET", "POST"])
def checkout():
    items, subtotal = cart_items()
    if not items:
        flash("Your book bag is empty.", "warning")
        return redirect(url_for("main.books"))
    governorates = current_app.config["GOVERNORATES"]
    delivery_fee = None
    shipping_rates = current_app.config["SHIPPING_RATES"]
    free_threshold = free_shipping_threshold()
    free_delivery = subtotal >= free_threshold and subtotal > 0
    selected_governorate = ""
    if request.method == "POST":
        form = request.form
        customer_name = form.get("customer_name", "").strip()
        phone = form.get("phone", "").strip()
        address = form.get("address", "").strip()
        notes = form.get("notes", "").strip()
        selected_governorate = resolve_governorate(form.get("governorate", "")) or ""
        digits = normalize_phone(phone)
        method_key = form.get("payment_method", "")
        payment_method = {"cod": "Cash on Delivery", "transfer": TRANSFER_LABEL}.get(method_key, "")
        if method_key == "transfer" and not transfer_enabled():
            payment_method = ""
        email = (form.get("email") or "").strip()
        email_ok = (not email) or (len(email) <= 180 and bool(
            re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]{2,}", email)))
        receipt_blob = receipt_mime = None
        receipt_name = ""
        receipt_error = None
        if payment_method == TRANSFER_LABEL:
            receipt_blob, receipt_mime, receipt_name, receipt_error = receipt_files.validate(
                request.files.get("receipt"))
        if (not customer_name or len(customer_name) > 120 or len(address) < 8 or len(address) > 1000
                or len(notes) > 500 or not (11 == len(digits) and digits.startswith("01"))
                or not selected_governorate or not payment_method
                or not email_ok or receipt_error):
            flash(receipt_error or "Check your name, Egyptian mobile number, governorate, full address, email if you gave one, and payment method.", "danger")
            return render_template("checkout.html", items=items, subtotal=subtotal,
                                   delivery_fee=delivery_fee, governorates=governorates,
                                   shipping_rates=shipping_rates, free_threshold=free_threshold,
                                   free_delivery=free_delivery,
                                   selected_governorate=selected_governorate)
        if selected_governorate not in shipping_rates:
            flash(f"Delivery pricing has not been configured for {selected_governorate} yet. Please contact the bookstore before placing this order.", "danger")
            return render_template("checkout.html", items=items, subtotal=subtotal,
                                   delivery_fee=None, governorates=governorates,
                                   shipping_rates=shipping_rates, free_threshold=free_threshold,
                                   free_delivery=free_delivery,
                                   selected_governorate=selected_governorate)
        # Re-read every book and price from the database; never trust client-submitted totals.
        fresh_items, fresh_subtotal = [], Decimal("0.00")
        for item in items:
            book = db.session.get(Book, item["book"].id)
            qty = int(item["quantity"])
            if not book or qty < 1 or qty > 100 or book.price is None or Decimal(str(book.price)) < 0:
                flash("One of the items in your book bag is invalid. Please review it.", "danger")
                return redirect(url_for("main.cart"))
            fresh_items.append((book, qty))
            fresh_subtotal += Decimal(str(book.price)) * qty
        fresh_free_delivery = fresh_subtotal >= free_threshold and fresh_subtotal > 0
        delivery_fee = (Decimal("0.00") if fresh_free_delivery
                        else Decimal(str(shipping_rates[selected_governorate])))
        order = Order(
            order_number="CQ-" + uuid4().hex[:10].upper(), customer_name=customer_name,
            phone=phone, governorate=selected_governorate,
            city=form.get("city", "").strip()[:100], address=address,
            notes=notes or None, subtotal=fresh_subtotal, delivery_fee=delivery_fee,
            total=fresh_subtotal + delivery_fee, payment_method=payment_method,
            status=STATUS_AWAITING if payment_method == TRANSFER_LABEL else "Pending",
            email=email or None, lang=session.get("lang", "en"),
            user_id=current_user.id if current_user.is_authenticated else None
        )
        try:
            db.session.add(order)
            db.session.flush()
            for book, qty in fresh_items:
                result = db.session.execute(update(Book).where(
                    Book.id == book.id, Book.stock >= qty, Book.price == book.price
                ).values(stock=Book.stock - qty))
                if result.rowcount != 1:
                    raise ValueError(book.title)
                db.session.add(OrderItem(order_id=order.id, book_id=book.id,
                    title_snapshot=book.title, unit_price=book.price, quantity=qty))
            if current_user.is_authenticated:
                CartItem.query.filter_by(user_id=current_user.id).delete(synchronize_session=False)
            db.session.commit()
        except ValueError as exc:
            db.session.rollback()
            flash(f"Not enough stock remains for {exc}. Please update your book bag.", "danger")
            return redirect(url_for("main.cart"))
        except Exception:
            db.session.rollback()
            current_app.logger.exception("Checkout transaction failed")
            flash("We could not place the order. Your book bag has been kept; please try again.", "danger")
            return redirect(url_for("main.checkout"))
        session["cart"] = {}
        if payment_method == TRANSFER_LABEL:
            # The order waits for a human to check the transfer, so the shopper
            # is not told it is confirmed yet, and the owner is told a receipt
            # is waiting.
            receipt = receipt_files.store(order, receipt_blob, receipt_mime, receipt_name)
            db.session.commit()
            receipt_files.grant_access(session, order)
            notify_order(order, event="placed", audience="owner", base_url=request.url_root,
                         note=f"A transfer receipt is waiting for review for order {order.order_number}.")
            return render_template("order_success.html", order=order, receipt=receipt, email_sent=False)
        # Only claim an email when one was actually handed to the mailer.
        email_sent = notify_order(order, event="placed", base_url=request.url_root)
        return render_template("order_success.html", order=order, email_sent=email_sent)
    return render_template("checkout.html", items=items, subtotal=subtotal,
                           delivery_fee=delivery_fee, governorates=governorates,
                           shipping_rates=shipping_rates, free_threshold=free_threshold,
                           free_delivery=free_delivery,
                           selected_governorate=selected_governorate)


@main_bp.route("/track-order", methods=["GET", "POST"])
def track_order():
    if request.method == "POST":
        order_number = request.form.get("order_number", "").strip().upper()
        phone = normalize_phone(request.form.get("phone", ""))
        candidate = Order.query.filter_by(order_number=order_number).first()
        if candidate and phone and normalize_phone(candidate.phone) == phone:
            receipt_files.grant_access(session, candidate)
            return redirect(url_for("main.view_order", order_number=candidate.order_number))
        flash("We couldn't find an order matching those details.", "danger")
    return render_template("track_order.html", order=None)


def _accessible_order(order_number):
    """An order this browser has already proved it owns."""
    order = Order.query.filter_by(order_number=(order_number or "").strip().upper()).first()
    if order is None or order.id not in set(session.get("order_access", [])):
        abort(404)
    return order


@main_bp.route("/track-order/<order_number>")
def view_order(order_number):
    return render_template("track_order.html", order=_accessible_order(order_number))


@main_bp.post("/track-order/<order_number>/receipt")
def upload_receipt(order_number):
    order = _accessible_order(order_number)
    if order.payment_method != TRANSFER_LABEL:
        abort(400)
    blob, mime, name, error = receipt_files.validate(request.files.get("receipt"))
    if error:
        flash(error, "danger")
        return redirect(url_for("main.view_order", order_number=order.order_number))
    receipt_files.store(order, blob, mime, name)
    order.status = STATUS_AWAITING
    db.session.commit()
    notify_order(order, event="placed", audience="owner", base_url=request.url_root,
                 note=f"A new transfer receipt is waiting for review for order {order.order_number}.")
    flash("New receipt received. We will review it and confirm your order.", "success")
    return redirect(url_for("main.view_order", order_number=order.order_number))


@main_bp.get("/receipt/<public_id>")
def view_receipt(public_id):
    """Serve a receipt to the admin, or to the customer who owns that order.

    Anyone else gets a 404, so the URL says nothing about whether an order or a
    receipt exists.
    """
    receipt = PaymentReceipt.query.filter_by(public_id=(public_id or "").strip()).first()
    if receipt is None or not receipt_files.can_view(receipt, current_user, session):
        abort(404)
    payload = receipt_files.payload(receipt)
    if payload is None:
        abort(404)
    if isinstance(payload, bytes):
        # The receipt lives in the database; serve those bytes directly.
        response = send_file(io.BytesIO(payload), mimetype=receipt.mime,
                             as_attachment=False, download_name=receipt.original_name)
    else:
        # A receipt uploaded before the bytes moved into the database.
        response = send_file(payload, mimetype=receipt.mime, as_attachment=False,
                             download_name=receipt.original_name, conditional=True)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Content-Security-Policy"] = "default-src 'none'; sandbox"
    response.headers["Cache-Control"] = "private, no-store"
    return response


@main_bp.route("/track-order/<order_number>")
def track_order_link(order_number):
    """The link inside every order email. Signed, so no phone number is needed
    and no one can page through other people's orders."""
    order = Order.query.filter_by(order_number=(order_number or "").strip().upper()).first()
    if not order or not track_token_valid(request.args.get("token", ""), order.order_number):
        flash("That tracking link is not valid. Enter your order number and phone instead.", "danger")
        return redirect(url_for("main.track_order"))
    receipt_files.grant_access(session, order)
    return render_template("track_order.html", order=order)


@main_bp.route("/my-orders")
@login_required
def my_orders():
    orders = Order.query.filter_by(user_id=current_user.id).order_by(Order.created_at.desc()).all()
    return render_template("my_orders.html", orders=orders)


@main_bp.route("/wishlist")
@login_required
def wishlist():
    saved = WishlistItem.query.filter_by(user_id=current_user.id).order_by(WishlistItem.created_at.desc()).all()
    return render_template("wishlist.html", saved=saved)


@main_bp.post("/wishlist/toggle/<int:book_id>")
@login_required
def toggle_wishlist(book_id):
    book = Book.query.get_or_404(book_id)
    saved = WishlistItem.query.filter_by(user_id=current_user.id, book_id=book.id).first()
    if saved:
        db.session.delete(saved)
        flash("Removed from your wishlist.", "success")
    else:
        db.session.add(WishlistItem(user_id=current_user.id, book_id=book.id))
        flash("Saved to your wishlist.", "success")
    db.session.commit()
    return redirect(request.referrer or url_for("main.wishlist"))


@main_bp.post("/book/<int:book_id>/review")
def submit_review(book_id):
    book = Book.query.get_or_404(book_id)
    form = request.form
    name = (form.get("reviewer_name") or "").strip()
    if current_user.is_authenticated and not name:
        name = current_user.name
    rating = form.get("rating", type=int)
    title = (form.get("title") or "").strip()[:160]
    body = (form.get("body") or "").strip()

    if not name or len(name) > 120:
        flash("Add the name to show with your review.", "danger")
    elif rating not in (1, 2, 3, 4, 5):
        flash("Choose a rating from 1 to 5 stars.", "danger")
    elif len(body) < 15:
        flash("Write at least a sentence or two about the book.", "danger")
    elif current_user.is_authenticated and Review.query.filter_by(book_id=book.id, user_id=current_user.id).first():
        flash("You have already reviewed this title.", "warning")
    else:
        db.session.add(Review(book_id=book.id,
                              user_id=current_user.id if current_user.is_authenticated else None,
                              reviewer_name=name[:120], rating=rating,
                              title=title or None, body=body[:4000]))
        db.session.commit()
        flash("Thank you, your review is published.", "success")
    return redirect(url_for("main.book_detail", book_id=book.id) + "#reviews")


@main_bp.route("/privacy")
def privacy_policy():
    return render_template("policy.html", page_title="Privacy Policy", page_key="privacy")

@main_bp.route("/returns")
def returns_policy():
    return render_template("policy.html", page_title="Returns & Exchanges", page_key="returns")

@main_bp.route("/contact")
def contact():
    return render_template("policy.html", page_title="Contact", page_key="contact")
