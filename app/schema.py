"""Create the tables and apply the additive migrations, once, safely.

Two things make this worth its own module:

* a hosted deploy starts several gunicorn workers at the same moment, and a
  redeploy can start them while the previous release is still serving, so two
  processes can try to create the same table at once. On Postgres we take a
  transaction advisory lock first: the second process waits, then finds
  everything already in place.
* a database that has been running for a while may predate a column, so the
  additive `ALTER TABLE` steps are here too, guarded by an inspection of the
  live table rather than by a version number we would have to remember.
"""
import logging
import os

from sqlalchemy import inspect, text

log = logging.getLogger(__name__)

# Any constant works; every process of this app uses the same one.
LOCK_KEY = 725143091
CATALOGUE_LOCK = 725143092

# Columns added after the first release. Order matters only for readability.
ADDED_COLUMNS = {
    "order": (("user_id", "INTEGER"), ("email", "VARCHAR(180)"), ("lang", "VARCHAR(8)")),
    "payment_receipt": (("data", "BYTEA"),),
}


def ensure_schema(db):
    """Create what is missing, on whichever database DATABASE_URL points at."""
    engine = db.engine
    postgres = engine.dialect.name == "postgresql"
    preparer = engine.dialect.identifier_preparer
    with engine.begin() as connection:
        if postgres:
            connection.execute(text("SELECT pg_advisory_xact_lock(:key)"), {"key": LOCK_KEY})
        db.metadata.create_all(bind=connection, checkfirst=True)

        for table_name, columns in ADDED_COLUMNS.items():
            if not inspect(connection).has_table(table_name):
                continue
            existing = {column["name"] for column in inspect(connection).get_columns(table_name)}
            for name, sql_type in columns:
                if name in existing:
                    continue
                connection.execute(text(
                    f"ALTER TABLE {preparer.quote(table_name)} "
                    f"ADD COLUMN {preparer.quote(name)} {sql_type}"
                ))
                log.info("added column %s.%s", table_name, name)

        # Indexes declared on the models that an older database may not have.
        for table in db.metadata.sorted_tables:
            for index in table.indexes:
                index.create(bind=connection, checkfirst=True)


def ensure_catalogue(db):
    """Fill an empty database with the catalogue and the demo reviews.

    On a host with no shell (Vercel) nobody can run `bootstrap.py` after the
    deploy, so the first request does it: the shop comes up with books instead
    of an empty catalogue. It only ever acts when the book table is empty, so a
    shop that has real stock is never touched, and the Postgres lock means two
    cold starts at the same moment cannot both seed it.

    Returns True when it seeded something.
    """
    from app.models import Book

    if (os.getenv("SEED_CATALOGUE", "1") or "").strip().lower() in ("0", "false", "no", "off"):
        return False

    def _seed_if_empty():
        if Book.query.count():
            return False
        import seed_demo
        import seed_reviews

        seed_demo.seed()
        seed_reviews.seed()
        log.info("seeded an empty catalogue")
        return True

    if db.engine.dialect.name != "postgresql":
        # SQLite is a single local file; a lock here would deadlock against the
        # seeder's own connection.
        return _seed_if_empty()

    with db.engine.begin() as connection:
        connection.execute(text("SELECT pg_advisory_xact_lock(:key)"), {"key": CATALOGUE_LOCK})
        empty = connection.execute(text("SELECT count(*) FROM book")).scalar() == 0
        if not empty:
            return False
        return _seed_if_empty()


def ensure_admin(db):
    """Create the store owner's account the first time the app starts.

    The password comes from the environment and is hashed immediately; it is
    never stored anywhere else. An existing account with that email is left
    alone, so changing ADMIN_PASSWORD does not silently reset a password the
    owner has since changed in the app.
    """
    from app.models import User

    email = (os.getenv("ADMIN_EMAIL") or "").strip()
    password = os.getenv("ADMIN_PASSWORD") or ""
    if not email or not password:
        log.warning("ADMIN_EMAIL / ADMIN_PASSWORD are not set: no admin account will be created.")
        return None
    if User.query.filter_by(email=email).first():
        return None
    admin = User(name="Store Admin", email=email, is_admin=True)
    admin.set_password(password)
    db.session.add(admin)
    try:
        db.session.commit()
        log.info("created admin account %s", email)
        return admin
    except Exception:
        # Two workers raced; the other one created it.
        db.session.rollback()
        return None
