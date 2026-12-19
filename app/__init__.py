import os
from datetime import datetime, timedelta, timezone
import json
import math
from urllib.parse import urlsplit
from flask import Flask
from flask_login import LoginManager
from flask_sqlalchemy import SQLAlchemy
from flask_wtf.csrf import CSRFProtect
from dotenv import load_dotenv

_APP_ENV = (os.getenv("APP_ENV") or "").strip().lower()
# Vercel sets VERCEL=1 inside its functions. The filesystem there is read-only
# apart from /tmp, and every request may hit a fresh instance.
ON_VERCEL = bool(os.getenv("VERCEL"))
if _APP_ENV in ("production", "prod"):
    # A hosted deploy reads its configuration from the environment it was given,
    # and nothing else: a stray .env file in the folder must never be able to
    # weaken a production setting.
    APP_ENV = "production"
    PRODUCTION = True
else:
    load_dotenv()
    APP_ENV = (os.getenv("APP_ENV") or "development").strip().lower()
    PRODUCTION = APP_ENV in ("production", "prod")


def database_uri():
    """The database this process talks to.

    Render and Neon both hand out `postgres://…`, which SQLAlchemy 2 rejects,
    and a hosted database refuses an unencrypted connection, so a URL with no
    `sslmode` gets one. A local database (the SQLite default, or a Postgres on
    this machine) is left exactly as it was given.
    """
    url = (os.getenv("DATABASE_URL") or "").strip()
    if not url:
        return "sqlite:///chapter_quill.db"
    if url.startswith("postgres://"):
        url = "postgresql://" + url[len("postgres://"):]
    if url.startswith("postgresql://"):
        # Name the driver explicitly. SQLAlchemy 2.1 defaults `postgresql://` to
        # psycopg (v3) and 2.0 defaults to psycopg2, so leaving it implicit makes
        # the deploy depend on which library happens to be installed.
        url = "postgresql+psycopg2://" + url[len("postgresql://"):]
    if url.startswith("postgresql") and "sslmode=" not in url:
        parts = urlsplit(url)
        host = (parts.hostname or "").lower()
        local = host in ("", "localhost", "127.0.0.1", "::1") or "host=/" in (parts.query or "")
        if not local:
            url += ("&" if parts.query else "?") + "sslmode=require"
    return url
db = SQLAlchemy()
login_manager = LoginManager()
csrf = CSRFProtect()
login_manager.login_view = "auth.login"

def store_zone():
    """The timezone the shop reports times in. Same default as the mailer."""
    try:
        from zoneinfo import ZoneInfo
        return ZoneInfo(os.getenv("STORE_TIMEZONE", "Africa/Cairo"))
    except Exception:
        return timezone(timedelta(hours=2))


def create_app():
    app = Flask(__name__)
    secret_key = (os.getenv("SECRET_KEY") or "").strip()
    if PRODUCTION and (len(secret_key) < 32 or secret_key.startswith("dev-only")):
        # A known session key means anyone can forge a login, so a real deploy
        # refuses to start rather than run quietly insecurely.
        raise RuntimeError(
            "SECRET_KEY must be a long random value when APP_ENV=production. "
            "Render generates one from render.yaml; anywhere else run: "
            "python -c \"import secrets; print(secrets.token_urlsafe(48))\""
        )
    app.config["SECRET_KEY"] = secret_key or "dev-only-change-me"
    app.config["SQLALCHEMY_DATABASE_URI"] = database_uri()
    if ON_VERCEL and not app.config["SQLALCHEMY_DATABASE_URI"].startswith(("postgresql", "postgres")):
        raise RuntimeError(
            "DATABASE_URL must be the Postgres (Neon) connection string: Vercel has no "
            "writable disk, so a SQLite file cannot survive a request."
        )
    app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
    if app.config["SQLALCHEMY_DATABASE_URI"].startswith("postgresql"):
        # A hosted database drops idle connections: Neon suspends the compute,
        # Render restarts the service. Pre-ping turns that into a reconnect
        # instead of a 500 on the first request after a quiet hour.
        app.config["SQLALCHEMY_ENGINE_OPTIONS"] = {
            "pool_pre_ping": True,
            "pool_recycle": 280,
            "pool_size": 5,
            "max_overflow": 5,
        }
    app.config["STORE_NAME"] = os.getenv("STORE_NAME", "Chapter & Quill")
    app.config["CONTACT_EMAIL"] = os.getenv("CONTACT_EMAIL", "")
    app.config["CONTACT_PHONE"] = os.getenv("CONTACT_PHONE", "")
    app.config["CONTACT_ADDRESS"] = os.getenv("CONTACT_ADDRESS", "")
    # A receipt upload must not be able to fill the disk or the request body:
    # the per-file limit is enforced in app/receipts.py, this caps the request.
    # Vercel rejects a request body over 4.5 MB before the app sees it, so the
    # default there is smaller than on a normal server.
    default_receipt_mb = "4" if ON_VERCEL else "8"
    try:
        receipt_mb = float(os.getenv("RECEIPT_MAX_MB", default_receipt_mb))
    except ValueError:
        receipt_mb = float(default_receipt_mb)
    app.config["RECEIPT_MAX_MB"] = receipt_mb
    # A little room for the other form fields; the file itself is capped in
    # app/receipts.py. Kept tight because a serverless host caps the whole
    # request body (Vercel: 4.5 MB) before the app ever sees it.
    app.config["MAX_CONTENT_LENGTH"] = int((receipt_mb + 0.4) * 1024 * 1024)
    app.config["PERMANENT_SESSION_LIFETIME"] = timedelta(days=30)
    app.config["SESSION_COOKIE_HTTPONLY"] = True
    app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
    secure_cookie = os.getenv("COOKIE_SECURE", "1" if PRODUCTION else "0") == "1"
    app.config["SESSION_COOKIE_SECURE"] = secure_cookie
    app.config["REMEMBER_COOKIE_HTTPONLY"] = True
    app.config["REMEMBER_COOKIE_SAMESITE"] = "Lax"
    app.config["REMEMBER_COOKIE_SECURE"] = secure_cookie
    app.config["WTF_CSRF_TIME_LIMIT"] = 3600
    governorates = ["Cairo", "Giza", "Alexandria", "Qalyubia", "Beheira", "Matrouh", "Kafr El Sheikh", "Gharbia", "Monufia", "Dakahlia", "Damietta", "Port Said", "Ismailia", "Suez", "North Sinai", "South Sinai", "Sharqia", "Faiyum", "Beni Suef", "Minya", "Assiut", "Sohag", "Qena", "Luxor", "Aswan", "Red Sea", "New Valley"]
    app.config["GOVERNORATES"] = governorates
    try:
        configured_rates = json.loads(os.getenv("SHIPPING_RATES_JSON", "{}"))
        if not isinstance(configured_rates, dict):
            raise ValueError("Shipping rates must be a JSON object.")
        rates = {str(k): float(v) for k, v in configured_rates.items()}
        allowed_governorates = set(governorates)
        if any(k not in allowed_governorates or not math.isfinite(v) or v < 0 for k, v in rates.items()):
            raise ValueError("Shipping rates contain an unknown governorate or invalid fee.")
        app.config["SHIPPING_RATES"] = rates
    except (ValueError, TypeError):
        raise RuntimeError("SHIPPING_RATES_JSON must contain valid governorate names and non-negative numeric fees.")

    try:
        free_threshold = float(os.getenv("FREE_SHIPPING_THRESHOLD", "1500"))
        if not math.isfinite(free_threshold) or free_threshold < 0:
            raise ValueError
    except ValueError:
        raise RuntimeError("FREE_SHIPPING_THRESHOLD must be a non-negative number.")
    app.config["FREE_SHIPPING_THRESHOLD"] = free_threshold

    if os.getenv("TRUST_PROXY", "1" if PRODUCTION else "0") == "1":
        # A hosted deploy terminates TLS in front of the app. Without this every
        # generated link would say http:// and the secure cookies would be
        # dropped, so the shop would forget every basket on the live site.
        from werkzeug.middleware.proxy_fix import ProxyFix

        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)
    if PRODUCTION:
        app.config["PREFERRED_URL_SCHEME"] = "https"

    db.init_app(app)
    login_manager.init_app(app)
    csrf.init_app(app)

    from app.models import User
    @login_manager.user_loader
    def load_user(user_id):
        return db.session.get(User, int(user_id))

    from app.routes import main_bp
    from app.auth import auth_bp
    from app.admin import admin_bp
    from app.api import api_bp
    from app.lists import lists_bp
    app.register_blueprint(main_bp)
    app.register_blueprint(auth_bp, url_prefix="/account")
    app.register_blueprint(admin_bp, url_prefix="/admin")
    app.register_blueprint(api_bp)
    app.register_blueprint(lists_bp)

    from app.shop import cart_summary

    from app import transfer as transfer_option
    from app import receipts as receipt_files
    from flask import session as _session

    @app.context_processor
    def inject_payment_options():
        return {
            "transfer_enabled": transfer_option.enabled(),
            "transfer_label": transfer_option.LABEL,
            "transfer": transfer_option.details(),
            "transfer_fields": transfer_option.FIELDS,
            "transfer_instructions": transfer_option.instructions(_session.get("lang", "en")),
            "receipt_max_mb": receipt_files.max_mb_label(),
        }

    @app.context_processor
    def inject_store_context():
        # Every page needs the bag badge and the drawer contents.
        from app import mailer as mail_layer
        from app import receipts as receipt_layer
        from app import status as status_layer

        def order_status(value):
            """A status in the customer's words, in the current language."""
            return status_layer.for_order(value, _session.get("lang", "en"))

        def receipt_state(value):
            return receipt_layer.state_label(value, _session.get("lang", "en"))

        return {"cart_summary": cart_summary(), "mail_configured": mail_layer.mail_enabled(),
                "order_status": order_status, "receipt_state": receipt_state,
                "receipt_size": receipt_layer.human_size,
                "receipt_is_image": receipt_layer.is_image}

    @app.template_filter("dt")
    def dt_filter(value):
        # Numeric dates read the same in both languages, so an Arabic page
        # never shows an English month or AM/PM inside an Arabic sentence.
        # Times are stored in UTC and shown in the shop's own timezone, the
        # same conversion the order emails already do.
        if not value:
            return ""
        moment = value if value.tzinfo else value.replace(tzinfo=timezone.utc)
        return moment.astimezone(store_zone()).strftime("%d/%m/%Y · %H:%M")

    @app.template_filter("date")
    def date_filter(value):
        if not value:
            return ""
        moment = value if value.tzinfo else value.replace(tzinfo=timezone.utc)
        return moment.astimezone(store_zone()).strftime("%d/%m/%Y")

    @app.errorhandler(404)
    def not_found(_error):
        # A mistyped or stale URL should still look like the bookshop.
        from flask import render_template as _render
        from app.models import Book
        try:
            picks = (Book.query.filter(Book.stock > 0)
                     .order_by(Book.created_at.desc()).limit(4).all())
        except Exception:
            picks = []
        return _render("404.html", picks=picks, ratings={}), 404

    @app.template_filter("money")
    def money_filter(value):
        # Plain digits: they read left-to-right on their own inside Arabic text,
        # and keeping them as text lets whole sentences translate as one string.
        return f"{float(value or 0):,.2f}"

    @app.errorhandler(413)
    def upload_too_large(_error):
        # The request body is capped before it is ever parsed; say so kindly.
        from flask import render_template as _render
        return _render("too_large.html"), 413

    from app import arabic as arabic_layer
    from flask import session

    @app.after_request
    def translate_response(response):
        # Arabic is rendered by rewriting the English page: see app/arabic.py.
        if session.get("lang") != "ar":
            return response
        if response.mimetype != "text/html" or response.direct_passthrough:
            return response
        try:
            html = response.get_data(as_text=True)
        except (RuntimeError, UnicodeDecodeError):
            return response
        translated, _ = arabic_layer.translate_html(html)
        response.set_data(translated)
        return response

    with app.app_context():
        # Tables, additive migrations and the store owner's account. Safe to run
        # in every gunicorn worker at once: see app/schema.py.
        from app import schema as schema_layer
        schema_layer.ensure_schema(db)
        # Transfer details are edited in the admin; seed obvious placeholders
        # once so there is something to edit, and never overwrite real values.
        from app import transfer as _transfer
        _transfer.seed_placeholders()
        db.session.commit()
        schema_layer.ensure_admin(db)
        # A fresh database comes up with the catalogue; an existing one is
        # never touched. See app/schema.py.
        schema_layer.ensure_catalogue(db)

    @app.get("/healthz")
    def healthz():
        # The host's health check: prove the app answers *and* that the database
        # does, so a bad DATABASE_URL fails the deploy instead of the shop.
        from sqlalchemy import text as _sql
        db.session.execute(_sql("SELECT 1"))
        return {"status": "ok"}

    return app
