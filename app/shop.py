"""Shared store helpers: the book bag, free-delivery threshold and rating summaries.

Kept out of the blueprints so the storefront, the JSON API and the admin all read the
same numbers from one place.
"""
from decimal import Decimal

from flask import current_app, session
from flask_login import current_user
from sqlalchemy import func

from app import db
from app.models import Book, CartItem, Review

DEFAULT_FREE_SHIPPING = Decimal("1500")


def free_shipping_threshold():
    value = current_app.config.get("FREE_SHIPPING_THRESHOLD", DEFAULT_FREE_SHIPPING)
    try:
        threshold = Decimal(str(value))
    except Exception:
        return DEFAULT_FREE_SHIPPING
    return threshold if threshold.is_finite() and threshold >= 0 else DEFAULT_FREE_SHIPPING


def cart_items():
    """Return [(book, quantity, line_total)] and the subtotal for the current visitor."""
    result, subtotal = [], Decimal("0.00")
    if current_user.is_authenticated:
        rows = CartItem.query.filter_by(user_id=current_user.id).all()
        source = [(str(row.book_id), row.quantity) for row in rows]
    else:
        source = list(session.get("cart", {}).items())
    for book_id, quantity in source:
        try:
            book = db.session.get(Book, int(book_id))
            quantity = int(quantity)
        except (TypeError, ValueError):
            continue
        if book and quantity > 0 and book.price is not None:
            line = Decimal(str(book.price)) * quantity
            result.append({"book": book, "quantity": quantity, "line_total": line})
            subtotal += line
    return result, subtotal


def cart_summary():
    """Everything the nav badge, the cart drawer and checkout need in one dict."""
    items, subtotal = cart_items()
    threshold = free_shipping_threshold()
    count = sum(item["quantity"] for item in items)
    remaining = threshold - subtotal
    if remaining < 0:
        remaining = Decimal("0")
    progress = 100.0 if threshold <= 0 else min(100.0, float(subtotal) / float(threshold) * 100.0)
    return {
        "items": items,
        "subtotal": subtotal,
        "count": count,
        "threshold": threshold,
        "remaining": remaining,
        "progress": round(progress, 1),
        "free_delivery": bool(items) and subtotal >= threshold,
    }


def rating_map(book_ids):
    """{book_id: {'avg': float, 'count': int}} for approved reviews of the given books."""
    ids = [int(i) for i in book_ids]
    if not ids:
        return {}
    rows = (db.session.query(Review.book_id, func.avg(Review.rating), func.count(Review.id))
            .filter(Review.book_id.in_(ids), Review.is_approved.is_(True))
            .group_by(Review.book_id).all())
    return {book_id: {"avg": round(float(avg or 0), 2), "count": int(count)} for book_id, avg, count in rows}


def rating_for(book_id):
    return rating_map([book_id]).get(book_id, {"avg": 0.0, "count": 0})


def review_summary(book_id):
    """Rating summary with the 5→1 star distribution used on the product page."""
    rows = (db.session.query(Review.rating, func.count(Review.id))
            .filter(Review.book_id == book_id, Review.is_approved.is_(True))
            .group_by(Review.rating).all())
    counts = {stars: 0 for stars in range(1, 6)}
    for stars, count in rows:
        if stars in counts:
            counts[stars] = int(count)
    total = sum(counts.values())
    weighted = sum(stars * counts[stars] for stars in counts)
    return {
        "total": total,
        "average": round(weighted / total, 2) if total else 0.0,
        "counts": counts,
        "percent": {stars: (round(counts[stars] / total * 100) if total else 0) for stars in counts},
    }
