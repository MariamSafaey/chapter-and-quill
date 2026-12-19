"""JSON endpoints used by the storefront's live search, quick view and cart drawer.

Every mutation returns the whole cart payload, so the drawer and the nav badge are
always rebuilt from one server answer instead of being patched up in the browser.
"""
from decimal import Decimal

from flask import Blueprint, jsonify, request, session
from flask_login import current_user
from sqlalchemy import or_

from app import db
from app.i18n import current_lang
from app.arabic import t as _t
from app.models import Book, CartItem, ReadingList, Review, ReviewVote
from app.shop import cart_summary, rating_map, review_summary

api_bp = Blueprint("api", __name__, url_prefix="/api")


def money(value):
    return f"{Decimal(str(value)):.2f}"


def book_payload(book, rating=None):
    return {
        "id": book.id,
        "title": book.title,
        "author": book.author,
        "price": money(book.price),
        "cover_url": book.cover_url,
        "category": book.category.name if book.category else None,
        "isbn": book.isbn,
        "stock": book.stock,
        "url": f"/book/{book.id}",
        "rating": (rating or {}).get("avg", 0.0),
        "rating_count": (rating or {}).get("count", 0),
    }


def cart_payload(extra=None):
    summary = cart_summary()
    payload = {
        "ok": True,
        "count": summary["count"],
        "subtotal": money(summary["subtotal"]),
        "threshold": money(summary["threshold"]),
        "remaining": money(summary["remaining"]),
        "progress": summary["progress"],
        "free_delivery": summary["free_delivery"],
        "items": [{
            "book_id": item["book"].id,
            "title": item["book"].title,
            "author": item["book"].author,
            "price": money(item["book"].price),
            "quantity": item["quantity"],
            "line_total": money(item["line_total"]),
            "cover_url": item["book"].cover_url,
            "stock": item["book"].stock,
            "url": f"/book/{item['book'].id}",
        } for item in summary["items"]],
    }
    if extra:
        payload.update(extra)
    return payload


@api_bp.get("/search")
def search():
    q = (request.args.get("q") or "").strip()
    limit = min(max(request.args.get("limit", 8, type=int), 1), 20)
    if len(q) < 2:
        return jsonify({"ok": True, "query": q, "count": 0, "results": []})
    from app.search import search_books
    books = search_books(q)[:limit]
    ratings = rating_map([book.id for book in books])
    return jsonify({
        "ok": True,
        "query": q,
        "count": len(books),
        "results": [book_payload(book, ratings.get(book.id)) for book in books],
    })


@api_bp.get("/quick-view/<int:book_id>")
def quick_view(book_id):
    book = Book.query.get_or_404(book_id)
    reviews = (Review.query.filter_by(book_id=book.id, is_approved=True)
               .order_by(Review.created_at.desc()).limit(3).all())
    return jsonify({
        "ok": True,
        "book": book_payload(book, rating_map([book.id]).get(book.id)),
        "description": book.description or "",
        "publisher": book.publisher,
        "edition": book.edition,
        "language": book.language,
        "pages": book.pages,
        "summary": review_summary(book.id),
        "reviews": [{
            "name": r.reviewer_name,
            "rating": r.rating,
            "title": r.title,
            "body": r.body,
            "created": r.created_at.strftime("%d %b %Y"),
        } for r in reviews],
    })


@api_bp.get("/cart")
def cart():
    return jsonify(cart_payload())


def _localise(message):
    """JSON replies bypass the HTML translator, so translate messages here."""
    if current_lang() == "ar":
        return _t(message)
    return message


def _apply_quantity(book, action, qty):
    """Set the bag line for one book. Returns a short message for the drawer."""
    if current_user.is_authenticated:
        row = CartItem.query.filter_by(user_id=current_user.id, book_id=book.id).first()
        current = row.quantity if row else 0
    else:
        cart = session.get("cart", {})
        current = int(cart.get(str(book.id), 0))
        row = None

    if action == "remove":
        target = 0
    elif action == "set":
        target = qty
    elif action == "dec":
        target = current - 1
    else:  # inc
        target = current + 1
    target = max(0, min(target, book.stock))

    if current_user.is_authenticated:
        if target <= 0:
            if row:
                db.session.delete(row)
        elif row:
            row.quantity = target
        else:
            db.session.add(CartItem(user_id=current_user.id, book_id=book.id, quantity=target))
        db.session.commit()
    else:
        cart = session.get("cart", {})
        if target <= 0:
            cart.pop(str(book.id), None)
        else:
            cart[str(book.id)] = target
        session["cart"] = cart

    if target <= 0:
        return f"{book.title} removed from your bag."
    if target == current and book.stock == 0:
        return "This title is out of stock."
    return f"{book.title} · {target} in your bag."


@api_bp.post("/cart/add/<int:book_id>")
def add_to_cart(book_id):
    book = Book.query.get_or_404(book_id)
    if book.stock < 1:
        return jsonify({"ok": False, "message": _localise("This title is out of stock."), **cart_payload()}), 409
    message = _apply_quantity(book, "inc", 1)
    return jsonify(cart_payload({"message": _localise(message)}))


@api_bp.post("/cart/line/<int:book_id>")
def update_line(book_id):
    book = Book.query.get_or_404(book_id)
    data = request.get_json(silent=True) or request.form
    action = (data.get("action") or "inc").lower()
    if action not in {"inc", "dec", "set", "remove"}:
        return jsonify({"ok": False, "message": _localise("Unknown action.")}), 400
    try:
        qty = int(data.get("qty", 1))
    except (TypeError, ValueError):
        qty = 1
    message = _apply_quantity(book, action, qty)
    return jsonify(cart_payload({"message": _localise(message)}))


@api_bp.post("/review/<int:review_id>/helpful")
def review_helpful(review_id):
    review = Review.query.get_or_404(review_id)
    if current_user.is_authenticated:
        voter_key = f"u:{current_user.id}"
    else:
        voter_key = session.get("review_voter")
        if not voter_key:
            from uuid import uuid4
            voter_key = f"g:{uuid4().hex}"
            session["review_voter"] = voter_key
    existing = ReviewVote.query.filter_by(review_id=review.id, voter_key=voter_key).first()
    if existing:
        db.session.delete(existing)
        voted = False
    else:
        db.session.add(ReviewVote(review_id=review.id, voter_key=voter_key))
        voted = True
    db.session.commit()
    return jsonify({"ok": True, "voted": voted, "helpful": len(review.votes)})


@api_bp.post("/lists/<int:list_id>/add")
def add_reading_list(list_id):
    """Put every in-stock book of a reading list into the bag, one copy each."""
    reading_list = ReadingList.query.get_or_404(list_id)
    added = skipped = 0
    for book in reading_list.books:
        if book.stock < 1:
            skipped += 1
            continue
        if current_user.is_authenticated:
            row = CartItem.query.filter_by(user_id=current_user.id, book_id=book.id).first()
            have = row.quantity if row else 0
        else:
            have = int(session.get("cart", {}).get(str(book.id), 0))
        if have < 1:
            _apply_quantity(book, "set", 1)
        added += 1
    message = f"{added} books added to your bag."
    if skipped:
        message += f" {skipped} out of stock."
    return jsonify(cart_payload({"message": _localise(message), "added": added, "skipped": skipped}))
