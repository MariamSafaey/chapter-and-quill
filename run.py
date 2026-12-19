import os

from app import create_app

app = create_app()

if __name__ == "__main__":
    # The development server is for this machine only: single process, debugger
    # on, not built for the internet. A deploy uses `gunicorn wsgi:app`.
    if (os.getenv("APP_ENV") or "").strip().lower() in ("production", "prod"):
        raise SystemExit("APP_ENV=production: run `gunicorn wsgi:app` instead of run.py")
    app.run(debug=True)
