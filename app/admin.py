from app.mailer import notify_order
from app import receipts as receipt_files
from app import settings
from app import transfer as transfer_option
from app.transfer import STATUS_AWAITING
from app.arabic import t as _t
from app.i18n import current_lang


def _label(text):
    """Chart labels are drawn in the browser, so translate them here."""
    return _t(text) if current_lang() == "ar" else text
from functools import wraps
from flask import Blueprint, render_template, request, redirect, url_for, flash, abort
from flask_login import login_required, current_user
from app import db
from app.models import Book, Category, Order, OrderItem, WishlistItem, CartItem, Review
from app.shop import rating_map, review_summary
from decimal import Decimal, InvalidOperation
from datetime import datetime, timedelta

admin_bp = Blueprint("admin", __name__)

def admin_required(fn):
    @wraps(fn)
    @login_required
    def wrapper(*args, **kwargs):
        if not current_user.is_admin:
            abort(403)
        return fn(*args, **kwargs)
    return wrapper

@admin_bp.route("/")
@admin_required
def dashboard():
    from sqlalchemy import func

    closed = ("Cancelled", "Returned")
    status_rows = db.session.query(Order.status, func.count(Order.id)).group_by(Order.status).all()
    category_rows = db.session.query(Category.name, func.count(Book.id)).outerjoin(
        Book, Book.category_id == Category.id
    ).group_by(Category.id, Category.name).all()

    # Money and volume, ignoring cancelled/returned orders.
    live = db.session.query(
        func.count(Order.id), func.coalesce(func.sum(Order.total), 0),
        func.coalesce(func.sum(Order.subtotal), 0)
    ).filter(~Order.status.in_(closed)).one()
    orders_count, revenue, net_sales = int(live[0]), Decimal(str(live[1])), Decimal(str(live[2]))
    units_sold = int(db.session.query(func.coalesce(func.sum(OrderItem.quantity), 0)).join(
        Order, Order.id == OrderItem.order_id).filter(~Order.status.in_(closed)).scalar() or 0)
    average_order = (revenue / orders_count) if orders_count else Decimal("0")

    # Revenue for the last 14 days, zero-filled so the line has no gaps.
    today = datetime.utcnow().date()
    start = today - timedelta(days=13)
    daily_rows = db.session.query(func.date(Order.created_at), func.sum(Order.total)).filter(
        Order.created_at >= datetime.combine(start, datetime.min.time()),
        ~Order.status.in_(closed)
    ).group_by(func.date(Order.created_at)).all()
    daily = {str(day): float(total or 0) for day, total in daily_rows}
    revenue_labels, revenue_values = [], []
    for offset in range(14):
        day = start + timedelta(days=offset)
        revenue_labels.append(day.strftime("%d %b"))
        revenue_values.append(round(daily.get(day.isoformat(), 0.0), 2))

    # Best sellers by units.
    top_rows = db.session.query(OrderItem.title_snapshot, func.sum(OrderItem.quantity)).join(
        Order, Order.id == OrderItem.order_id).filter(~Order.status.in_(closed)).group_by(
        OrderItem.title_snapshot).order_by(func.sum(OrderItem.quantity).desc()).limit(6).all()
    top_labels = [row[0] for row in top_rows]
    top_values = [int(row[1]) for row in top_rows]

    ratings = rating_map([book.id for book in Book.query.all()])
    rated = [r for r in ratings.values() if r["count"]]
    average_rating = round(sum(r["avg"] for r in rated) / len(rated), 2) if rated else 0.0

    review_rows = Review.query.order_by(Review.created_at.desc()).limit(8).all()

    return render_template(
        "admin.html",
        books=Book.query.order_by(Book.title).all(), books_count=Book.query.count(),
        orders=Order.query.order_by(Order.created_at.desc()).limit(12).all(),
        low_stock=Book.query.filter(Book.stock <= 5).count(),
        low_stock_books=Book.query.filter(Book.stock <= 5).order_by(Book.stock.asc()).limit(6).all(),
        pending_orders=Order.query.filter(Order.status == "Pending").count(),
        status_labels=[_label(row[0]) for row in status_rows], status_values=[row[1] for row in status_rows],
        category_labels=[row[0] for row in category_rows], category_values=[row[1] for row in category_rows],
        revenue=f"{revenue:,.2f}", net_sales=f"{net_sales:,.2f}",
        orders_count=orders_count, units_sold=units_sold,
        average_order=f"{average_order:,.2f}",
        revenue_labels=revenue_labels, revenue_values=revenue_values,
        top_labels=top_labels, top_values=top_values,
        average_rating=average_rating, review_total=Review.query.count(),
        reviews=review_rows, ratings=ratings,
    )


def save_book(book=None):
    categories = Category.query.order_by(Category.name).all()
    f = request.form
    try:
        title = f.get("title", "").strip()
        author = f.get("author", "").strip()
        price = Decimal(f.get("price", ""))
        stock = int(f.get("stock", ""))
        category_raw = f.get("category_id", "").strip()
        category_id = int(category_raw) if category_raw else None
        if (not title or len(title) > 220 or not author or len(author) > 180
                or not price.is_finite() or price < 0 or price > Decimal("99999999.99")
                or stock < 0 or stock > 1000000
                or (category_id is not None and not db.session.get(Category, category_id))):
            raise ValueError("invalid fields")
        if book is None:
            book = Book()
            db.session.add(book)
        book.title, book.author, book.price, book.stock = title, author, price, stock
        book.isbn = f.get("isbn", "").strip()[:30] or None
        book.publisher = f.get("publisher", "").strip()[:180] or None
        book.edition = f.get("edition", "").strip()[:80] or None
        book.language = f.get("language", "English").strip()[:40] or "English"
        book.description = f.get("description", "").strip() or None
        cover = f.get("cover_url", "").strip()
        if cover:
            # A cover may be an absolute http(s) URL, or a site-relative path such as
            # /static/covers/x.jpg (what the seeded catalogue uses). Protocol-relative
            # "//host" is rejected: it points off-site.
            local_path = cover.startswith("/") and not cover.startswith("//")
            if not (local_path or cover.startswith("https://") or cover.startswith("http://")):
                raise ValueError("invalid cover URL")
            if any(ch in cover for ch in "\r\n\t "):
                raise ValueError("invalid cover URL")
        book.cover_url = cover or None
        book.category_id = category_id
        db.session.commit()
        flash("Book details saved.", "success")
        return redirect(url_for("admin.dashboard"))
    except (KeyError, ValueError, InvalidOperation):
        db.session.rollback()
        flash("Check title, author, price, stock, category, and cover URL. Values must be valid.", "danger")
        return render_template("book_form.html", categories=categories, book=book)

@admin_bp.route("/books/new", methods=["GET", "POST"])
@admin_required
def new_book():
    if request.method == "POST":
        return save_book()
    return render_template("book_form.html", categories=Category.query.order_by(Category.name).all(), book=None)

@admin_bp.route("/books/<int:book_id>/edit", methods=["GET", "POST"])
@admin_required
def edit_book(book_id):
    book = Book.query.get_or_404(book_id)
    if request.method == "POST":
        return save_book(book)
    return render_template("book_form.html", categories=Category.query.order_by(Category.name).all(), book=book)

@admin_bp.post("/books/<int:book_id>/delete")
@admin_required
def delete_book(book_id):
    book = Book.query.get_or_404(book_id)
    if OrderItem.query.filter_by(book_id=book.id).first():
        flash("This book is part of an order history and cannot be deleted. Set its stock to zero instead.", "warning")
    else:
        WishlistItem.query.filter_by(book_id=book.id).delete(synchronize_session=False)
        CartItem.query.filter_by(book_id=book.id).delete(synchronize_session=False)
        db.session.delete(book)
        db.session.commit()
        flash("Book deleted from the catalogue.", "success")
    return redirect(url_for("admin.dashboard"))


@admin_bp.post("/orders/<int:order_id>/status")
@admin_required
def update_order_status(order_id):
    order = Order.query.get_or_404(order_id)
    allowed = {"Pending", "Confirmed", "Processing", "Shipped", "Out for delivery", "Delivered",
               "Cancelled", "Returned", STATUS_AWAITING}
    status = request.form.get("status")
    if status not in allowed:
        abort(400)
    previous_status = order.status
    changed = previous_status != status
    order.status = status
    db.session.commit()
    if changed:
        notify_order(order, event="status", previous_status=previous_status)
    flash("Order status updated.", "success")
    return redirect(url_for("admin.dashboard"))


@admin_bp.route("/transfer", methods=["GET", "POST"])
@admin_required
def transfer_settings():
    """Where the shop owner edits the account customers transfer to."""
    if request.method == "POST":
        changed = transfer_option.save(request.form)
        db.session.commit()
        flash(f"Transfer details saved ({len(changed)} field(s) changed)." if changed
              else "Nothing changed.", "success")
        return redirect(url_for("admin.transfer_settings"))
    current = {key: settings.get(setting_key, "")
               for key, setting_key, _env, _label in transfer_option.FIELDS}
    return render_template(
        "transfer_settings.html",
        current=current,
        fields=transfer_option.FIELDS,
        placeholder=transfer_option.is_placeholder(),
        blocked=transfer_option.blocking_fields(),
        live=transfer_option.enabled(),
        instructions=settings.get("transfer.instructions", ""),
        instructions_ar=settings.get("transfer.instructions_ar", ""),
        shown=settings.get("transfer.enabled", "1") != "0",
    )


@admin_bp.post("/orders/<int:order_id>/receipt/approve")
@admin_required
def approve_receipt(order_id):
    """Approve a transfer receipt: the order is confirmed and the customer is
    told by email, which is the first message they get about the order."""
    order = Order.query.get_or_404(order_id)
    receipt = order.latest_receipt
    if receipt is None or receipt.status != "pending":
        flash("There is no receipt waiting for review on this order.", "warning")
        return redirect(url_for("admin.dashboard"))
    receipt.status = "approved"
    receipt.reviewed_at = datetime.utcnow()
    receipt.reviewed_by = current_user.email
    order.status = "Confirmed"
    db.session.commit()
    notify_order(order, event="placed", audience="customer")
    flash(f"Receipt approved. Order {order.order_number} is confirmed and the customer has been emailed.", "success")
    return redirect(url_for("admin.dashboard"))


@admin_bp.post("/orders/<int:order_id>/receipt/reject")
@admin_required
def reject_receipt(order_id):
    order = Order.query.get_or_404(order_id)
    reason = (request.form.get("reason") or "").strip()[:500]
    receipt = order.latest_receipt
    if receipt is None or receipt.status != "pending":
        flash("There is no receipt waiting for review on this order.", "warning")
        return redirect(url_for("admin.dashboard"))
    if len(reason) < 4:
        flash("Write a short reason so the customer knows what to fix.", "danger")
        return redirect(url_for("admin.dashboard"))
    receipt.status = "rejected"
    receipt.rejection_reason = reason
    receipt.reviewed_at = datetime.utcnow()
    receipt.reviewed_by = current_user.email
    if order.status == STATUS_AWAITING:
        order.status = "Pending"
    db.session.commit()
    flash(f"Receipt rejected. {order.order_number} is waiting for a new receipt; the customer sees the reason on the tracking page.", "success")
    return redirect(url_for("admin.dashboard"))


@admin_bp.post("/reviews/<int:review_id>/moderate")
@admin_required
def moderate_review(review_id):
    review = Review.query.get_or_404(review_id)
    action = request.form.get("action")
    if action == "hide":
        review.is_approved = False
        flash("Review hidden from the storefront.", "success")
    elif action == "show":
        review.is_approved = True
        flash("Review published again.", "success")
    elif action == "delete":
        db.session.delete(review)
        flash("Review deleted.", "success")
    else:
        abort(400)
    db.session.commit()
    return redirect(url_for("admin.dashboard") + "#reviews")
