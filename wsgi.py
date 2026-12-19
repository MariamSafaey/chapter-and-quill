"""The entry point a production server uses: `gunicorn wsgi:app`.

The Flask development server is never used on a host: it is single-process,
prints a warning, and is not built to face the internet. Gunicorn imports this
module and calls the app it finds here.
"""
from app import create_app

app = create_app()
