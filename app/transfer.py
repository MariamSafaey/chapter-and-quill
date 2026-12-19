"""Bank transfer / InstaPay: the account a customer transfers to.

The values are editable from the admin and stored in the database; the
environment variables are the fallback, so a shop that never opens the admin
page can still configure everything in `.env`.

On first run the store seeds obvious placeholders. Every seeded value starts
with the word PLACEHOLDER, so a real customer can never mistake them for a real
account, and the admin shows a red warning until they are replaced.
"""
import os

from app import settings

LABEL = "Bank transfer / InstaPay"
STATUS_AWAITING = "Awaiting transfer review"

PLACEHOLDER_PREFIX = "PLACEHOLDER"

FIELDS = (
    ("bank", "transfer.bank", "TRANSFER_BANK_NAME", "Bank"),
    ("account_name", "transfer.account_name", "TRANSFER_ACCOUNT_NAME", "Account name"),
    ("account_number", "transfer.account_number", "TRANSFER_ACCOUNT_NUMBER", "Account number"),
    ("iban", "transfer.iban", "TRANSFER_IBAN", "IBAN"),
    ("instapay", "transfer.instapay", "TRANSFER_INSTAPAY", "InstaPay address"),
)

SEEDS = {
    "transfer.bank": f"{PLACEHOLDER_PREFIX} — bank name",
    "transfer.account_name": f"{PLACEHOLDER_PREFIX} — account holder name",
    "transfer.account_number": f"{PLACEHOLDER_PREFIX} — 0000 0000 0000 0000",
    "transfer.iban": f"{PLACEHOLDER_PREFIX} — EG00 0000 0000 0000 0000 0000 0000",
    "transfer.instapay": f"{PLACEHOLDER_PREFIX} — name@instapay",
    "transfer.instructions": "",
    "transfer.instructions_ar": "",
}


def seed_placeholders():
    """Write the placeholders once, so the admin has something to edit."""
    for key, value in SEEDS.items():
        if settings.get(key, "") == "":
            settings.put(key, value)


def _value(setting_key, env_name):
    """The admin value, unless it is only a seeded placeholder, in which case
    the environment is still allowed to supply the real one."""
    stored = settings.get(setting_key, "")
    if stored and not stored.strip().upper().startswith(PLACEHOLDER_PREFIX):
        return stored
    return (os.getenv(env_name) or "").strip()


def details():
    return {key: _value(setting_key, env_name)
            for key, setting_key, env_name, _label in FIELDS}


def instructions(lang="en"):
    if lang == "ar":
        arabic = settings.get("transfer.instructions_ar", "") or (os.getenv("TRANSFER_INSTRUCTIONS_AR") or "").strip()
        if arabic:
            return arabic
    return settings.get("transfer.instructions", "") or (os.getenv("TRANSFER_INSTRUCTIONS") or "").strip()


def placeholder_fields():
    values = details()
    return [label for key, _s, _e, label in FIELDS
            if (values.get(key) or "").strip().upper().startswith(PLACEHOLDER_PREFIX)]


def empty_fields():
    values = details()
    return [label for key, _s, _e, label in FIELDS if not (values.get(key) or "").strip()]


def blocking_fields():
    """Fields that keep the method off the checkout page entirely.

    A placeholder or an empty line is not a real account, and showing a
    working-looking account number that is not the shop's is the worst thing
    this feature could do. So: incomplete means invisible.
    """
    return empty_fields() + placeholder_fields()


def is_placeholder():
    return bool(placeholder_fields())


def enabled():
    """True only when the switch is on and every field is a real value."""
    flag = settings.get("transfer.enabled", "")
    if not flag:
        flag = (os.getenv("TRANSFER_ENABLED", "1") or "").strip()
    if flag.strip() == "0":
        return False
    return not blocking_fields()


def save(form):
    """Store what the admin submitted and return the keys that changed."""
    changed = []
    for _key, setting_key, _env_name, _label in FIELDS:
        value = (form.get(setting_key) or "").strip()[:200]
        if settings.get(setting_key, "") != value:
            settings.put(setting_key, value)
            changed.append(setting_key)
    for setting_key, field in (("transfer.instructions", "transfer.instructions"),
                               ("transfer.instructions_ar", "transfer.instructions_ar")):
        value = (form.get(field) or "").strip()[:500]
        if settings.get(setting_key, "") != value:
            settings.put(setting_key, value)
            changed.append(setting_key)
    settings.put("transfer.enabled", "1" if form.get("transfer_enabled") else "0")
    return changed
