"""Editable settings: the database wins, the environment is the fallback."""
import os

from app import db
from app.models import Setting


def get(key, default=""):
    row = db.session.get(Setting, key)
    if row is not None and (row.value or "").strip():
        return row.value
    return default


def put(key, value):
    row = db.session.get(Setting, key)
    if row is None:
        row = Setting(key=key, value=value or "")
        db.session.add(row)
    else:
        row.value = value or ""
    return row


def env_or(key, env_name, default=""):
    """Database first, then the environment variable, then the default."""
    value = get(key, "")
    if value:
        return value
    return (os.getenv(env_name) or default).strip()
