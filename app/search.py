"""Forgiving catalogue search: Arabic spelling variants, Arabic digits, typos and partial words."""
import re
import unicodedata
from difflib import SequenceMatcher

from app.arabic import catalog
from app.models import Book

_MARKS = re.compile("[\u0610-\u061A\u064B-\u065F\u0670\u06D6-\u06ED\u0640]")   # tashkeel, tatweel
_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")
_WEIGHT = {"title": 1.0, "author": 0.75, "category": 0.5, "publisher": 0.35}


def normalize(text):
    s = unicodedata.normalize("NFKC", text or "").translate(_DIGITS)
    s = _MARKS.sub("", s)
    s = re.sub("[أإآٱ]", "ا", s).replace("ى", "ي").replace("ة", "ه").replace("ؤ", "و").replace("ئ", "ي")
    s = re.sub(r"[^\w\s]", " ", s.lower())
    return re.sub(r"\s+", " ", s).strip()


def _words(text):
    out = []
    for w in normalize(text).split():
        if len(w) > 4 and w.startswith("ال"):      # Arabic "the"
            w = w[2:]
        out.append(w)
    return out


def _field_words(book):
    ar = catalog()
    fields = {
        "title": [book.title, ar.get(book.title, "")],
        "author": [book.author, ar.get(book.author, "")],
        "category": [book.category.name if book.category else "", ar.get(book.category.name, "") if book.category else ""],
        "publisher": [book.publisher or ""],
    }
    return {k: [w for text in v for w in _words(text)] for k, v in fields.items()}


def _match(token, word):
    if token == word:
        return 1.0
    if len(token) >= 2 and word.startswith(token):
        return 0.9
    if len(token) >= 3 and token in word:
        return 0.65
    if len(token) >= 4 and abs(len(token) - len(word)) <= 2:
        ratio = SequenceMatcher(None, token, word).ratio()
        if ratio >= 0.78:
            return ratio * 0.8
    return 0.0


def search_books(query):
    """Books matching every word of the query, best first. [] when nothing is close."""
    tokens = _words(query)
    digits = re.sub(r"\D", "", normalize(query))
    if not tokens:
        return []
    ranked = []
    for book in Book.query.all():
        isbn = re.sub(r"\D", "", book.isbn or "")
        if len(digits) >= 4 and digits in isbn:
            ranked.append((10.0, book))
            continue
        fields = _field_words(book)
        total = 0.0
        for token in tokens:
            best = max((_match(token, w) * _WEIGHT[f] for f, ws in fields.items() for w in ws), default=0.0)
            if best == 0.0:
                total = 0.0
                break
            total += best
        if total:
            if normalize(query) in normalize(book.title):
                total += 0.5
            ranked.append((total / len(tokens), book))
    ranked.sort(key=lambda pair: (-pair[0], pair[1].title))
    return [book for _, book in ranked]
