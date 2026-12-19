from flask import Blueprint, render_template, request, redirect, url_for, flash, session
from flask_login import login_user, logout_user, login_required, current_user
from app import db
from app.models import User, CartItem, Book

auth_bp = Blueprint("auth", __name__)

def _merge_guest_cart(user):
    guest_cart = session.get("cart", {})
    for book_id, qty in guest_cart.items():
        try:
            book = db.session.get(Book, int(book_id))
            qty = int(qty)
        except (TypeError, ValueError):
            continue
        if not book or qty < 1:
            continue
        row = CartItem.query.filter_by(user_id=user.id, book_id=book.id).first()
        if row:
            row.quantity = min(row.quantity + qty, book.stock)
        else:
            db.session.add(CartItem(user_id=user.id, book_id=book.id, quantity=min(qty, book.stock)))
    session["cart"] = {}
    db.session.commit()

@auth_bp.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        if not name or not email or len(password) < 8:
            flash("Enter your name, a valid email, and a password of at least 8 characters.", "danger")
        elif User.query.filter_by(email=email).first():
            flash("An account with this email already exists.", "danger")
        else:
            user = User(name=name, email=email)
            user.set_password(password)
            db.session.add(user)
            db.session.commit()
            login_user(user, remember=True)
            session.permanent = True
            _merge_guest_cart(user)
            next_url = request.args.get("next", "")
            if next_url.startswith("/") and not next_url.startswith("//"):
                return redirect(next_url)
            return redirect(url_for("main.home"))
    return render_template("auth.html", mode="register")

@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        user = User.query.filter_by(email=request.form.get("email", "").strip().lower()).first()
        if user and user.check_password(request.form.get("password", "")):
            login_user(user, remember=True)
            session.permanent = True
            _merge_guest_cart(user)
            next_url = request.args.get("next", "")
            if next_url.startswith("/") and not next_url.startswith("//"):
                return redirect(next_url)
            return redirect(url_for("admin.dashboard") if user.is_admin else url_for("main.home"))
        flash("Email or password is incorrect.", "danger")
    return render_template("auth.html", mode="login")

@auth_bp.post("/logout")
@login_required
def logout():
    logout_user()
    return redirect(url_for("main.home"))
