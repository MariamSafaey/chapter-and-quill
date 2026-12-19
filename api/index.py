"""The Vercel entrypoint.

Vercel looks for a Flask instance named `app` in one of a few fixed places, and
`wsgi.py` at the project root is one of them: with `flask` in requirements.txt
Vercel detects the Flask preset and runs this WSGI application as a single
function that answers every path. `vercel.json` points its function settings at
that file.

This module is the same application under the name Vercel uses for a
file-based function (`api/index.py` -> the `/api/index.py` route). It is here so
the project also works when the framework preset is set to "Other": in that
mode every request is routed here by the `routes` entry in vercel.json, and
this file is the one function that serves the shop.
"""
from wsgi import app

# Vercel's Python runtime accepts `app` (ASGI or WSGI) or `application` (WSGI).
application = app
