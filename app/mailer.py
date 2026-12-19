"""Transactional email for Chapter & Quill.

Any relay that speaks SMTP works (Resend, Postmark, Amazon SES, Mailgun, Brevo,
Gmail, a local Postfix). Nothing provider-specific is hard-coded: host, port,
security mode, credentials and the from address all come from environment
variables, so switching provider is a config change. See README, "Order emails".

Two rules this module keeps:

* a mail failure is logged and never fails the order;
* the customer is written to in the language they were shopping in.
"""
from __future__ import annotations

import logging
import os
import re
import smtplib
import ssl
import threading
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from email.message import EmailMessage
from email.utils import formataddr, formatdate, make_msgid
from urllib.parse import urlparse

from flask import current_app, render_template, request
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer

from app.arabic import t as translate_ar

log = logging.getLogger("app.mailer")

TRACK_SALT = "order-track"
TRACK_MAX_AGE = 60 * 60 * 24 * 365  # a year, so old confirmations keep working

STORE_TAGLINE = {"en": "An independent bookshop", "ar": "متجر كتب مستقل"}

# One line per status, written for the customer, not the admin.
STATUS_LINE = {
    "Pending": ("We have your order and it is waiting to be prepared.", "طلبك مسجل عندنا وفي انتظار التجهيز."),
    "Confirmed": ("Your order is confirmed and we have started preparing it.", "أكدنا طلبك وبدأنا تجهيزه."),
    "Processing": ("Your books are being packed right now.", "بنجهز كتبك ونحزمها الآن."),
    "Shipped": ("Your order has left the bookshop and is on its way to you.", "طلبك خرج من المكتبة وهو في طريقه إليك."),
    "Out for delivery": ("Your order is with the courier and should reach you today.", "طلبك مع مندوب التوصيل ويصل إليك اليوم."),
    "Delivered": ("Your order has been delivered. We hope you enjoy the read.", "تم تسليم طلبك. نتمنى لك قراءة ممتعة."),
    "Cancelled": ("Your order has been cancelled. Nothing will be charged on delivery.", "تم إلغاء طلبك، ولن يُحصَّل أي مبلغ عند الاستلام."),
    "Returned": ("We have recorded this order as returned. We will be in touch about the next step.", "سجلنا هذا الطلب كمرتجع، وسنتواصل معك بخصوص الخطوة التالية."),
}

THEME = {
    "en": {
        "dir": "ltr",
        "lang": "en",
        "align": "left",
        "align_end": "right",
        "font_display": "'CQ Display', Palatino, 'Palatino Linotype', Georgia, 'Times New Roman', serif",
        "font_body": "'CQ Text', 'Helvetica Neue', Helvetica, Arial, sans-serif",
    },
    "ar": {
        "dir": "rtl",
        "lang": "ar",
        "align": "right",
        "align_end": "left",
        "font_display": "'CQ Naskh', 'Noto Naskh Arabic', 'Traditional Arabic', Georgia, 'Times New Roman', serif",
        "font_body": "'CQ Arabic Sans', 'CQ Text', 'Noto Sans Arabic', Tahoma, Arial, 'DejaVu Sans', sans-serif",
    },
}


# ---------------------------------------------------------------- configuration

def _env(name, default=""):
    return (os.getenv(name) or default).strip()


def mail_enabled():
    """No SMTP_HOST means the store runs without email, exactly as before."""
    return bool(_env("SMTP_HOST"))


def _run_in_background():
    """A serverless host freezes the instance when the response is sent, so a
    background thread would never finish: there the mail goes out inline."""
    if os.getenv("VERCEL"):
        return False
    return _env("MAIL_ASYNC", "1").lower() not in ("0", "false", "no", "off")


FALLBACK_FROM_DOMAIN = "chapterandquill.example"
_ADDRESS_RE = re.compile(r"^[^@\s<>,;]+@[^@\s<>,;:]+\.[^@\s<>,;:]+$")


def _clean_address(value):
    """Return a bare, valid address from whatever was configured.

    Accepts "Name <addr>", a bare address, or a host that carries a port, and
    returns "" when nothing usable is left. A malformed From header makes the
    message invalid for most relays, so a bad value is dropped rather than used.
    """
    text = (value or "").strip()
    if not text:
        return ""
    match = re.search(r"<([^<>]*)>", text)
    if match:
        text = match.group(1).strip()
    if text.count("@") != 1:
        return ""
    local, _, domain = text.partition("@")
    domain = domain.split(":")[0].strip().rstrip(".")
    candidate = f"{local.strip()}@{domain}"
    return candidate if _ADDRESS_RE.match(candidate) else ""


def _from_address():
    """The envelope sender, always a valid address with no port or stray text."""
    for configured in (_env("SMTP_FROM"), _env("SMTP_USER")):
        cleaned = _clean_address(configured)
        if cleaned:
            return cleaned
    host = ""
    base = _env("PUBLIC_BASE_URL")
    if base:
        host = (urlparse(base if "//" in base else "//" + base).hostname or "").strip()
    if not host:
        owner = _store_owner()
        host = owner.split("@")[-1].strip() if "@" in owner else ""
    return _clean_address(f"orders@{host}") or f"orders@{FALLBACK_FROM_DOMAIN}"


def _from_header():
    name = _env("SMTP_FROM_NAME") or current_app.config.get("STORE_NAME", "Chapter & Quill")
    return formataddr((name, _from_address()))

def _store_owner():
    return _env("STORE_EMAIL") or current_app.config.get("CONTACT_EMAIL", "")


def _reply_to():
    return _env("REPLY_TO") or current_app.config.get("CONTACT_EMAIL", "") or None


# ------------------------------------------------------------------- utilities

def _money(value):
    return f"EGP {Decimal(str(value or 0)):,.2f}"


def _local_time(moment):
    """Orders are stored in UTC; the shop and its customers are in Cairo."""
    if moment is None:
        moment = datetime.utcnow()
    try:
        from zoneinfo import ZoneInfo

        return moment.replace(tzinfo=timezone.utc).astimezone(ZoneInfo(_env("STORE_TIMEZONE", "Africa/Cairo")))
    except Exception:
        return moment.replace(tzinfo=timezone.utc).astimezone(timezone(timedelta(hours=2)))


def _base_url(explicit=None):
    base = (explicit or _env("PUBLIC_BASE_URL")).strip()
    if not base:
        try:
            base = request.url_root
        except RuntimeError:
            base = "http://127.0.0.1:5000/"
    return base.rstrip("/")


def _serializer():
    return URLSafeTimedSerializer(current_app.secret_key, salt=TRACK_SALT)


def track_token(order_number):
    return _serializer().dumps({"o": order_number})


def track_token_valid(token, order_number):
    try:
        data = _serializer().loads(token or "", max_age=TRACK_MAX_AGE)
    except (BadSignature, SignatureExpired):
        return False
    return isinstance(data, dict) and data.get("o") == order_number


def track_url(order, base_url=None):
    return (f"{_base_url(base_url)}/track-order/{order.order_number}"
            f"?token={track_token(order.order_number)}")


def order_lang(order):
    lang = (getattr(order, "lang", None) or "en").lower()
    return lang if lang in ("ar", "en") else "en"


def customer_email(order):
    return ((getattr(order, "email", None) or "")
            or (order.user.email if getattr(order, "user", None) else "")).strip()


# ---------------------------------------------------------------------- sending

def _deliver(message):
    host = _env("SMTP_HOST")
    port = int(_env("SMTP_PORT", "587"))
    security = _env("SMTP_SECURITY", "starttls").lower()
    user = _env("SMTP_USER")
    password = os.getenv("SMTP_PASSWORD", "")
    timeout = float(_env("SMTP_TIMEOUT", "12"))
    try:
        if security == "ssl":
            server = smtplib.SMTP_SSL(host, port, timeout=timeout, context=ssl.create_default_context())
        else:
            server = smtplib.SMTP(host, port, timeout=timeout)
        with server as connection:
            connection.ehlo()
            if security == "starttls":
                connection.starttls(context=ssl.create_default_context())
                connection.ehlo()
            if user:
                connection.login(user, password)
            connection.send_message(message)
        log.info("mail sent to %s: %s", message["To"], message["Subject"])
        return True
    except Exception:
        log.exception("mail delivery failed for %s (%s); the order itself is unaffected",
                      message["To"], message["Subject"])
        return False


def send(to, subject, text, html, reply_to=None):
    """Build and hand off one message. Never raises."""
    try:
        if not mail_enabled():
            log.info("SMTP_HOST is not set: skipped mail to %s (%s)", to, subject)
            return False
        if not to:
            log.info("no recipient for %s: skipped", subject)
            return False
        message = EmailMessage()
        message["From"] = _from_header()
        message["To"] = to
        message["Subject"] = subject
        message["Date"] = formatdate(localtime=True)
        message["Message-ID"] = make_msgid(domain=_from_address().split("@")[-1] or None)
        message["Auto-Submitted"] = "auto-generated"
        reply = reply_to if reply_to is not None else _reply_to()
        if reply:
            message["Reply-To"] = reply
        message.set_content(text)
        message.add_alternative(html, subtype="html")
        if _run_in_background():
            threading.Thread(target=_deliver, args=(message,), daemon=True).start()
            return True
        return _deliver(message)
    except Exception:
        log.exception("could not build mail %r; the order itself is unaffected", subject)
        return False


# ------------------------------------------------------------------- rendering

def _store():
    return {
        "name": current_app.config.get("STORE_NAME", "Chapter & Quill"),
        "email": current_app.config.get("CONTACT_EMAIL", ""),
        "phone": current_app.config.get("CONTACT_PHONE", ""),
        "address": current_app.config.get("CONTACT_ADDRESS", ""),
        "url": _base_url(),
    }


def _order_facts(order, lang, base_url):
    items = []
    for item in order.items:
        line_total = Decimal(str(item.unit_price)) * item.quantity
        items.append({
            "title": item.title_snapshot,
            "qty": item.quantity,
            "unit": _money(item.unit_price),
            "line": _money(line_total),
        })
    address_lines = [order.customer_name, order.phone]
    area = ", ".join(part for part in [order.city, order.governorate] if part)
    if area:
        address_lines.append(area)
    address_lines.append(order.address)
    placed = _local_time(order.created_at)
    return {
        "order": order,
        "order_number": order.order_number,
        "customer_name": order.customer_name,
        "items": items,
        "item_count": sum(item.quantity for item in order.items),
        "subtotal": _money(order.subtotal),
        "delivery_free": not Decimal(str(order.delivery_fee or 0)),
        "delivery_amount": _money(order.delivery_fee),
        "total": _money(order.total),
        "payment_method": (translate_ar(order.payment_method) if lang == "ar" else order.payment_method),
        "address_lines": address_lines,
        "notes": order.notes,
        "placed_at": placed.strftime("%d/%m/%Y · %H:%M"),
        "track_url": track_url(order, base_url),
        "store": _store(),
        "status": order.status,
        "status_label": translate_ar(order.status) if lang == "ar" else order.status,
        "tagline": STORE_TAGLINE[lang],
    }


def _plain_text(lines):
    return "\n".join(lines) + "\n"


def order_confirmation_message(order, base_url=None):
    lang = order_lang(order)
    facts = _order_facts(order, lang, base_url)
    subject = (f"تم استلام طلبك · {order.order_number}" if lang == "ar"
               else f"Your order is confirmed · {order.order_number}")
    html = render_template(f"email/order_confirmation.{lang}.html", subject=subject,
                           theme=THEME[lang], **facts)
    if lang == "ar":
        lines = [
            f"شكرًا لك، {order.customer_name}. وصلنا طلبك وسنبدأ تجهيزه.",
            "",
            f"رقم الطلب: {order.order_number}",
            f"تاريخ الطلب: {facts['placed_at']}",
            "",
            "الكتب:",
        ]
        lines += [f"  {item['qty']} × {item['title']} — {item['line']}" for item in facts["items"]]
        lines += [
            "",
            f"المجموع الفرعي: {facts['subtotal']}",
            f"التوصيل: {'مجانًا' if facts['delivery_free'] else facts['delivery_amount']}",
            f"الإجمالي المستحق عند الاستلام: {facts['total']}",
            "",
            "عنوان التوصيل:",
        ]
        lines += [f"  {line}" for line in facts["address_lines"]]
        lines += [
            "",
            f"طريقة الدفع: {facts['payment_method']}",
            "",
            f"تتبّع طلبك: {facts['track_url']}",
            "",
            f"{facts['store']['name']} — {facts['store']['email']}",
        ]
    else:
        lines = [
            f"Thank you, {order.customer_name}. We have your order and have started preparing it.",
            "",
            f"Order number: {order.order_number}",
            f"Placed: {facts['placed_at']}",
            "",
            "Books:",
        ]
        lines += [f"  {item['qty']} x {item['title']} - {item['line']}" for item in facts["items"]]
        lines += [
            "",
            f"Subtotal: {facts['subtotal']}",
            f"Delivery: {'Free' if facts['delivery_free'] else facts['delivery_amount']}",
            f"Total due on delivery: {facts['total']}",
            "",
            "Delivery address:",
        ]
        lines += [f"  {line}" for line in facts["address_lines"]]
        lines += [
            "",
            f"Payment method: {facts['payment_method']}",
            "",
            f"Track your order: {facts['track_url']}",
            "",
            f"{facts['store']['name']} - {facts['store']['email']}",
        ]
    return subject, _plain_text(lines), html


def status_update_message(order, previous_status=None, base_url=None):
    lang = order_lang(order)
    facts = _order_facts(order, lang, base_url)
    headline_en, headline_ar = STATUS_LINE.get(
        order.status, ("Your order has been updated.", "تم تحديث حالة طلبك."))
    headline = headline_ar if lang == "ar" else headline_en
    facts["headline"] = headline
    facts["previous_status_label"] = (
        (translate_ar(previous_status) if lang == "ar" else previous_status) if previous_status else "")
    if lang == "ar":
        subject = f"تحديث على طلبك {order.order_number} · {facts['status_label']}"
        text_lines = [
            f"{headline}",
            "",
            f"رقم الطلب: {order.order_number}",
            f"الحالة الآن: {facts['status_label']}",
            f"الإجمالي المستحق عند الاستلام: {facts['total']}",
            "",
            f"تتبّع طلبك: {facts['track_url']}",
            "",
            f"{facts['store']['name']} — {facts['store']['email']}",
        ]
    else:
        subject = f"Order {order.order_number} · {facts['status_label']}"
        text_lines = [
            headline,
            "",
            f"Order number: {order.order_number}",
            f"Status now: {facts['status_label']}",
            f"Total due on delivery: {facts['total']}",
            "",
            f"Track your order: {facts['track_url']}",
            "",
            f"{facts['store']['name']} - {facts['store']['email']}",
        ]
    html = render_template(f"email/status_update.{lang}.html", subject=subject,
                           theme=THEME[lang], **facts)
    return subject, _plain_text(text_lines), html


def admin_new_order_message(order, base_url=None, note=""):
    facts = _order_facts(order, "en", base_url)
    facts["note"] = note
    facts["customer_email"] = customer_email(order) or "(not given)"
    facts["admin_url"] = f"{_base_url(base_url)}/admin/"
    subject = f"New order {order.order_number} · {facts['total']} · {order.customer_name}"
    lines = [
        f"New order {order.order_number} from {order.customer_name}.",
        "",
        f"Phone: {order.phone}",
        f"Email: {facts['customer_email']}",
        f"Address: {' | '.join(facts['address_lines'])}",
        f"Notes: {order.notes or '-'}",
        "",
    ]
    lines += [f"  {item['qty']} x {item['title']} - {item['line']}" for item in facts["items"]]
    lines += [
        "",
        f"Subtotal: {facts['subtotal']}",
        f"Delivery: {'Free' if facts['delivery_free'] else facts['delivery_amount']}",
        f"Total due on delivery: {facts['total']}",
        "",
        f"Admin: {facts['admin_url']}",
    ]
    if note:
        lines.insert(1, note)
        lines.insert(2, "")
    html = render_template("email/admin_order.html", subject=subject,
                           theme=THEME["en"], **facts)
    return subject, _plain_text(lines), html


# ----------------------------------------------------------------- public entry

def notify_order(order, event="placed", previous_status=None, base_url=None,
                 audience="both", note=""):
    """Send the customer (and, for a new order, the owner) their email.

    event:    "placed" for a new order, "status" for an admin status change.
    audience: "both", "customer" or "owner". A transfer order notifies the
              owner at checkout and the customer only once the transfer is
              approved, so a receipt that has not been reviewed yet never
              reaches the shopper as a confirmation.
    note:     a line for the owner copy, such as "a receipt is waiting".
    Wrapped whole: an order must never fail because mail did.

    Returns True only when the customer's message was handed to the mailer and
    accepted (queued for background delivery, or delivered when MAIL_ASYNC=0).
    Callers use this instead of assuming an email went out.
    """
    customer_accepted = False
    try:
        if not mail_enabled():
            log.info("order %s: SMTP not configured, no email sent", order.order_number)
            return False
        recipient = customer_email(order)
        if event == "placed":
            subject, text, html = order_confirmation_message(order, base_url)
        else:
            subject, text, html = status_update_message(order, previous_status, base_url)
        if audience in ("both", "customer"):
            if recipient:
                customer_accepted = bool(send(recipient, subject, text, html,
                                              reply_to=recipient if event == "status" else None))
            else:
                log.info("order %s has no customer email; customer copy skipped", order.order_number)
        if event == "placed" and audience in ("both", "owner"):
            owner = _store_owner()
            if owner and owner.lower() != recipient.lower():
                subject, text, html = admin_new_order_message(order, base_url, note=note)
                send(owner, subject, text, html, reply_to=recipient or None)
    except Exception:
        log.exception("order %s: email step failed (order kept)", getattr(order, "order_number", "?"))
    return customer_accepted
