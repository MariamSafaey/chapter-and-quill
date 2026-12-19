"""What an order status means to the customer, not to the shop.

The tracking page used to print the database word in a pill ("PENDING"), which
tells a shopper nothing: not what it means, not what happens next, not where the
order is. This module turns one status into the three things a customer needs:

* a plain-language name,
* one sentence about what happens next,
* the order's place on the four-step journey the page draws.

The sentences are the ones the order emails already send (app/mailer.py), so a
customer reading the email and the tracking page is told the same thing twice.
"""
from app.mailer import STATUS_LINE

# The journey a customer can see, in order: (step, English, Arabic).
STEPS = (
    ("confirmed", "Confirmed", "اتأكد"),
    ("prepared", "Prepared", "اتجهز"),
    ("shipped", "Shipped", "اتشحن"),
    ("delivered", "Delivered", "اتسلّم"),
)

# The name of the state, in the customer's words.
LABELS = {
    "Pending": ("Order received", "وصلنا طلبك"),
    "Awaiting transfer review": ("Checking your transfer", "بنراجع التحويل"),
    "Confirmed": ("Order confirmed", "الطلب اتأكد"),
    "Processing": ("Being prepared", "بنجهز طلبك"),
    "Shipped": ("On its way to you", "طلبك في الطريق"),
    "Out for delivery": ("Out for delivery", "مع مندوب التوصيل"),
    "Delivered": ("Delivered", "اتسلّم"),
    "Cancelled": ("Order cancelled", "الطلب ملغي"),
    "Returned": ("Order returned", "الطلب مرتجع"),
}

# What happens next, for the statuses the order emails do not describe, and for
# Pending, where the email line describes the state instead of the next step.
EXTRA_LINES = {
    "Pending": ("We will confirm it and start getting your books ready.",
                "هنأكد الطلب ونبدأ نجهز كتبك."),
    "Awaiting transfer review": (
        "We are checking the receipt you sent. Your order is confirmed as soon as it is approved.",
        "بنراجع الإيصال اللي بعته. الطلب يتأكد أول ما يتم قبوله."),
}

# How many of the four steps sit behind the order. A status that is missing here
# is off the journey (cancelled, returned), and the page draws no track.
COMPLETED_STEPS = {
    "Pending": 0,
    "Awaiting transfer review": 0,
    "Confirmed": 1,
    "Processing": 1,
    "Shipped": 2,
    "Out for delivery": 3,
    "Delivered": 4,
}

CLOSED = ("Cancelled", "Returned")


def for_order(status, lang="en"):
    """The label, the next-step sentence and the four-step track for one status."""
    arabic = lang == "ar"
    status = (status or "").strip()
    pair = LABELS.get(status)
    label = pair[1 if arabic else 0] if pair else status
    line = EXTRA_LINES.get(status) or STATUS_LINE.get(status)
    sentence = line[1 if arabic else 0] if line else ""
    completed = COMPLETED_STEPS.get(status)
    steps = []
    if completed is not None:
        for index, (_key, english, arabic_label) in enumerate(STEPS):
            if index < completed:
                state = "done"
            elif index == completed:
                state = "current"
            else:
                state = "todo"
            steps.append({"label": arabic_label if arabic else english, "state": state})
    if status == "Delivered":
        tone = "done"
    elif status in CLOSED:
        tone = "closed"
    else:
        tone = "live"
    return {"label": label, "sentence": sentence, "steps": steps,
            "tone": tone, "status": status, "closed": status in CLOSED}
