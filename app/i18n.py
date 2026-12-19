from flask import session, redirect, request, url_for
from app import arabic


def current_lang():
    return session.get("lang", "en")


_EN_PLURALS = {"review": "reviews", "book": "books", "title": "titles",
               "item": "items", "copy": "copies", "out of stock": "out of stock"}


def count_str(n, kind, case=None):
    """A count that reads correctly in the current language."""
    n = int(n)
    if current_lang() == "ar":
        return arabic.count(n, kind, case)
    if n == 1:
        return f"1 {kind}"
    return f"{n} {_EN_PLURALS.get(kind, kind + 's')}"


def money_cur(value):
    """An amount with its currency on the right side of the language."""
    amount = f"{float(value or 0):,.2f}"
    return f"{amount} ج.م" if current_lang() == "ar" else f"EGP {amount}"


def init_i18n(bp):
    @bp.app_context_processor
    def inject():
        lang = current_lang()
        return {
            "lang": lang,
            "is_rtl": lang == "ar",
            "t": (lambda s: arabic.t(s)) if lang == "ar" else (lambda s: s),
            "ar_catalog": arabic.catalog() if lang == "ar" else {},
            "count_str": count_str,
            "money_cur": money_cur,
        }

    @bp.route("/lang/<code>")
    def set_language(code):
        session["lang"] = "ar" if code == "ar" else "en"
        session.permanent = True
        ref = request.referrer or ""
        return redirect(ref if ref.startswith(request.host_url) else url_for("main.home"))
