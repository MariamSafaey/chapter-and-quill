"""Reading lists: curated sets of books (usually a course syllabus) bought in one tap."""
import re
from decimal import Decimal

from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from app import db
from app.models import Book, ReadingList, ReadingListEntry
from app.shop import rating_map

lists_bp = Blueprint("lists", __name__)


def _slugify(text):
    slug = re.sub(r"[^\w]+", "-", text.strip().lower(), flags=re.UNICODE).strip("-")
    return slug or "list"


def _total(reading_list):
    return sum((Decimal(str(b.price)) for b in reading_list.books), Decimal("0.00"))


@lists_bp.get("/lists")
def index():
    all_lists = ReadingList.query.order_by(ReadingList.title).all()
    return render_template("lists.html", reading_lists=all_lists, total=_total)


@lists_bp.get("/lists/<slug>")
def detail(slug):
    reading_list = ReadingList.query.filter_by(slug=slug).first_or_404()
    books = reading_list.books
    return render_template("list_detail.html", reading_list=reading_list, books=books,
                           ratings=rating_map([b.id for b in books]), total=_total(reading_list),
                           available=sum(1 for b in books if b.stock > 0))


@lists_bp.route("/admin/lists", methods=["GET", "POST"])
@login_required
def manage():
    if not current_user.is_admin:
        abort(404)
    if request.method == "POST":
        action = request.form.get("action")
        if action == "delete":
            target = db.session.get(ReadingList, request.form.get("id", type=int) or 0)
            if target:
                db.session.delete(target)
                db.session.commit()
                flash("Reading list deleted.", "success")
        else:
            title = (request.form.get("title") or "").strip()
            raw = [t for t in re.split(r"[\s,;]+", request.form.get("isbns", "")) if t]
            tokens, seen_tokens, duplicates = [], set(), 0
            for token in raw:
                key = re.sub(r"\D", "", token) or token.lower()
                if key in seen_tokens:
                    duplicates += 1
                    continue
                seen_tokens.add(key)
                tokens.append(token)
            books, missing = [], []
            for token in tokens:
                digits = re.sub(r"\D", "", token)
                match = Book.query.filter(Book.isbn.in_([token, digits])).first() if digits else None
                (books if match else missing).append(match or token)
            if not title or not books:
                flash("Give the list a title and at least one ISBN that exists in the catalogue.", "danger")
            else:
                slug, n = _slugify(title), 2
                while ReadingList.query.filter_by(slug=slug).first():
                    slug, n = f"{_slugify(title)}-{n}", n + 1
                rl = ReadingList(title=title, slug=slug, description=(request.form.get("description") or "").strip())
                seen = set()
                for pos, book in enumerate(b for b in books if not (b.id in seen or seen.add(b.id))):
                    rl.entries.append(ReadingListEntry(book_id=book.id, position=pos))
                db.session.add(rl)
                db.session.commit()
                flash(f"Reading list created with {len(rl.entries)} book{'s' if len(rl.entries) != 1 else ''}."
                      + (f" {duplicates} duplicate ISBN{'s' if duplicates != 1 else ''} ignored." if duplicates else "")
                      + (f" Not found: {', '.join(missing)}." if missing else ""), "success")
        return redirect(url_for("lists.manage"))
    return render_template("lists_admin.html", reading_lists=ReadingList.query.order_by(ReadingList.title).all())
