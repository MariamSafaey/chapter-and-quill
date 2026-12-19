"""Transfer receipts: the file a customer uploads to prove a bank or InstaPay transfer.

Security lives here, in one place:

* the real type is decided from the bytes, never from the filename or from the
  Content-Type the browser claimed;
* the row's name is generated here, and the customer's filename is kept only as
  a label;
* the bytes are kept in the database, so a deploy, a restart or a host that
  wipes its disk cannot lose a customer's proof of payment;
* they are handed out by a route that checks who is asking, and the response is
  never rendered as HTML.
"""
import hashlib
import os
import uuid

from flask import current_app

from app import db
from app.models import PaymentReceipt

# What we accept, and the extension we give it on disk (never the client's).
ALLOWED = {
    "image/jpeg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
    "application/pdf": ".pdf",
}
IMAGE_TYPES = {"image/jpeg", "image/png", "image/webp"}


def max_bytes():
    try:
        megabytes = float(os.getenv("RECEIPT_MAX_MB", "8"))
    except (TypeError, ValueError):
        megabytes = 8.0
    return int(megabytes * 1024 * 1024)


def max_mb_label():
    return f"{max_bytes() / (1024 * 1024):g}"


def sniff(blob):
    """The type, from the first bytes of the file itself."""
    if len(blob) < 12:
        return None
    if blob[:4] == b"RIFF" and blob[8:12] == b"WEBP":
        return "image/webp"
    if blob.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if blob.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if blob.startswith(b"%PDF-"):
        return "application/pdf"
    return None


def upload_dir():
    """Where receipts used to be written. Only read, for files stored before."""
    path = os.getenv("RECEIPT_UPLOAD_DIR") or os.path.join(current_app.instance_path, "receipts")
    return path


def validate(file_storage):
    """Read one upload and decide whether it is acceptable.

    Returns (blob, mime, original_name, error). Nothing touches the disk here,
    so a rejected file cannot leave anything behind.
    """
    if file_storage is None or not (file_storage.filename or "").strip():
        return None, None, "", "Attach a photo or a PDF of the transfer receipt."
    blob = file_storage.read(max_bytes() + 1)
    if not blob:
        return None, None, "", "That receipt file is empty. Please attach the screenshot again."
    if len(blob) > max_bytes():
        return None, None, "", (f"That file is larger than {max_mb_label()} MB. "
                                "Please attach a smaller photo or PDF.")
    mime = sniff(blob)
    if mime is None:
        return None, None, "", "That file is not a JPEG, PNG or WebP image, or a PDF."
    name = os.path.basename((file_storage.filename or "receipt").replace("\\", "/"))[:200]
    return blob, mime, name, None


def store(order, blob, mime, original_name):
    """Keep the file in the database, under a name we choose, and record it.

    The bytes go in the row (a bytea column on Postgres) rather than on disk:
    a host that redeploys or restarts has no disk to keep them on, and a receipt
    is the one file in this shop that cannot be regenerated.
    """
    receipt = PaymentReceipt(
        public_id=uuid.uuid4().hex,
        order_id=order.id,
        stored_name=uuid.uuid4().hex + ALLOWED[mime],
        original_name=original_name or "receipt",
        mime=mime,
        byte_size=len(blob),
        sha256=hashlib.sha256(blob).hexdigest(),
        status="pending",
        data=blob,
    )
    db.session.add(receipt)
    return receipt


def path_for(receipt):
    """The old on-disk location of a receipt, refusing anything that is not a
    bare generated name."""
    name = receipt.stored_name or ""
    if not name or name != os.path.basename(name) or "/" in name or "\\" in name or name.startswith("."):
        raise ValueError("unexpected stored name")
    return os.path.join(upload_dir(), name)


def payload(receipt):
    """What to serve: the bytes from the database, or a path for an old receipt.

    Returns bytes, a file path, or None when the file is gone.
    """
    blob = receipt.data
    if blob:
        return bytes(blob)
    try:
        path = path_for(receipt)
    except ValueError:
        return None
    return path if os.path.exists(path) else None


def grant_access(session, order):
    """Remember that this browser proved it owns the order."""
    ids = [existing for existing in session.get("order_access", []) if existing != order.id]
    session["order_access"] = (ids + [order.id])[-10:]


def can_view(receipt, user, session):
    order = receipt.order
    if user is not None and getattr(user, "is_authenticated", False):
        if getattr(user, "is_admin", False):
            return True
        if order.user_id and order.user_id == user.id:
            return True
    return order.id in set(session.get("order_access", []))


# What the admin is told about a receipt, in the customer's language too.
STATE_LABELS = {
    "pending": ("Receipt pending review", "الإيصال بانتظار المراجعة"),
    "approved": ("Receipt approved", "الإيصال مقبول"),
    "rejected": ("Receipt rejected", "الإيصال مرفوض"),
}


def state_label(status, lang="en"):
    pair = STATE_LABELS.get((status or "").strip())
    if not pair:
        return status or ""
    return pair[1 if lang == "ar" else 0]


def is_image(receipt):
    return (receipt.mime or "") in IMAGE_TYPES


def human_size(byte_size):
    """6 KB / 1.2 MB - a size the owner can judge before opening the file."""
    try:
        size = int(byte_size or 0)
    except (TypeError, ValueError):
        size = 0
    if size >= 1024 * 1024:
        return f"{size / (1024 * 1024):.1f} MB"
    return f"{max(1, round(size / 1024))} KB"
