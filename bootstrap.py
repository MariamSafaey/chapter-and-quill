"""Prepare a database for a deploy: tables, catalogue, reviews, admin account.

Run before the web server starts (it is the first half of the Render start
command). Idempotent, so it is safe on every boot and on a database that is
already full: books are matched by ISBN, categories by slug, reviews by
(book, reviewer), and the admin account is only created when its email is not
already in the database.

    python bootstrap.py
"""
import os
import sys


def main():
    from app import create_app, db

    app = create_app()
    with app.app_context():
        import seed_demo
        import seed_reviews

        seed_demo.seed()
        seed_reviews.seed()

        from app.models import Book, Category, Order, User

        print("bootstrap: database ready")
        print(f"  url      : {app.config['SQLALCHEMY_DATABASE_URI'].split('@')[-1]}")
        print(f"  books    : {Book.query.count()} in {Category.query.count()} categories")
        print(f"  orders   : {Order.query.count()}")
        admins = User.query.filter_by(is_admin=True).count()
        print(f"  admins   : {admins}" + ("" if admins else "  <-- set ADMIN_EMAIL and ADMIN_PASSWORD"))
        if not os.getenv("SECRET_KEY"):
            print("  WARNING  : SECRET_KEY is not set; sessions will not survive a restart")


if __name__ == "__main__":
    try:
        main()
    except Exception as error:            # a deploy should stop here, loudly
        print(f"bootstrap failed: {error}", file=sys.stderr)
        raise
