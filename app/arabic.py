"""Arabic rendering layer.

The store was written in English. Rather than hand-wrapping every template string,
the Arabic version is produced at render time: a dictionary maps each English
user-facing string to Arabic, and the HTML body is rewritten before it leaves the
server. Text nodes, plus a small whitelist of human-facing attributes
(placeholder, aria-label, title, alt, meta description), are translated.

Anything left in Latin script inside an Arabic page is wrapped in <bdi dir="ltr">
so it keeps its own direction (book titles, ISBNs, order numbers, prices, emails).

The same dictionary is exposed to the browser as window.__AR so client-side
messages (toasts, drawer copy, live-search empty state) follow the language too.
"""
import json
import os
import re
from html import escape
from html.parser import HTMLParser

CATALOG_PATH = os.path.join(os.path.dirname(__file__), "translations", "ar.json")

_SKIP_TAGS = {"script", "style", "textarea", "pre", "code", "svg"}
_NO_WRAP_TAGS = {"title", "option"}
_TRANSLATE_ATTRS = {"placeholder", "aria-label", "title", "alt", "content"}
_ARABIC_RE = re.compile(r"[\u0600-\u06FF\u0750-\u077F\uFB50-\uFDFF\uFE70-\uFEFF]")
_LATIN_RE = re.compile(r"[A-Za-z]")

_catalog = None
_patterns = None


def catalog():
    global _catalog
    if _catalog is None:
        try:
            with open(CATALOG_PATH, encoding="utf-8") as fh:
                _catalog = json.load(fh)
        except FileNotFoundError:
            _catalog = {}
    return _catalog


def _build_patterns():
    global _patterns
    if _patterns is not None:
        return _patterns
    compiled = []
    for key, value in catalog().items():
        if "{" not in key:
            continue
        parts = re.split(r"(\{\d\})", key)
        rx = "".join("(.+?)" if re.fullmatch(r"\{\d\}", part) else re.escape(part) for part in parts)
        compiled.append((re.compile("^" + rx + "$"), value))
    compiled.sort(key=lambda item: -len(item[0].pattern))
    _patterns = compiled
    return _patterns


def t(text):
    """Translate one string. Unknown strings come back unchanged."""
    if not text:
        return text
    key = " ".join(text.split())
    exact = catalog().get(key)
    if exact is not None:
        return exact
    for rx, value in _build_patterns():
        match = rx.match(key)
        if match:
            out = value
            for index, group in enumerate(match.groups()):
                out = out.replace("{%d}" % index, group)
            return out
    return text


def _looks_ltr(text):
    return bool(_LATIN_RE.search(text)) and not _ARABIC_RE.search(text)


class _Rewriter(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.out = []
        self.skip_depth = 0
        self.bdi_depth = 0
        self.stack = []
        self.found = []

    # -- helpers ---------------------------------------------------------
    def _attrs(self, attrs):
        rendered = []
        for name, value in attrs:
            if value is not None and name in _TRANSLATE_ATTRS and not self.skip_depth:
                new = t(value)
                if new != value:
                    self.found.append((value, new))
                    value = new
            if value is None:
                rendered.append(name)
            else:
                rendered.append(f'{name}="{escape(value, quote=True)}"')
        return (" " + " ".join(rendered)) if rendered else ""

    def _text(self, data):
        if not data.strip():
            self.out.append(data)
            return
        stripped = data.strip()
        lead = data[: len(data) - len(data.lstrip())]
        trail = data[len(data.rstrip()):]
        translated = t(stripped)
        if translated != stripped:
            self.found.append((stripped, translated))
            self.out.append(lead + escape(translated, quote=False) + trail)
            return
        in_nowrap = any(tag in _NO_WRAP_TAGS for tag in self.stack)
        if _looks_ltr(stripped) and not self.bdi_depth and not in_nowrap:
            self.out.append(f"{lead}<bdi dir=\"ltr\">{escape(stripped, quote=False)}</bdi>{trail}")
            return
        self.out.append(data)

    # -- parser hooks ----------------------------------------------------
    def handle_starttag(self, tag, attrs):
        self.out.append(f"<{tag}{self._attrs(attrs)}>")
        if tag not in {"br", "img", "input", "meta", "link", "hr", "source"}:
            self.stack.append(tag)
        if tag in _SKIP_TAGS:
            self.skip_depth += 1
        if tag == "bdi":
            self.bdi_depth += 1

    def handle_startendtag(self, tag, attrs):
        self.out.append(f"<{tag}{self._attrs(attrs)} />")

    def handle_endtag(self, tag):
        if tag in self.stack:
            while self.stack and self.stack.pop() != tag:
                pass
        if tag in _SKIP_TAGS and self.skip_depth:
            self.skip_depth -= 1
        if tag == "bdi" and self.bdi_depth:
            self.bdi_depth -= 1
        self.out.append(f"</{tag}>")

    def handle_data(self, data):
        if self.skip_depth:
            self.out.append(data)
        else:
            self._text(data)

    def handle_comment(self, data):
        self.out.append(f"<!--{data}-->")

    def handle_decl(self, decl):
        self.out.append(f"<!{decl}>")

    def handle_pi(self, data):
        self.out.append(f"<?{data}>")

    def result(self):
        return "".join(self.out)


def translate_html(html):
    parser = _Rewriter()
    parser.feed(html)
    parser.close()
    return parser.result(), parser.found


def collect(html):
    """Return the untranslated English strings found in a page (for catalog building)."""
    parser = _Rewriter()
    parser.feed(html)
    parser.close()
    return parser.found

# Arabic counts need the dual and the two plural buckets, not just a suffix.
# (one, two, 3-10, 11 and above)
_COUNT_FORMS = {
    "review": ("مراجعة واحدة", "مراجعتان", "{n} مراجعات", "{n} مراجعة"),
    "book": ("كتاب واحد", "كتابان", "{n} كتب", "{n} كتابًا"),
    "title": ("كتاب واحد", "كتابان", "{n} كتب", "{n} كتابًا"),
    "item": ("عنصر واحد", "عنصران", "{n} عناصر", "{n} عنصرًا"),
    "copy": ("نسخة واحدة", "نسختان", "{n} نسخ", "{n} نسخة"),
    "out of stock": ("كتاب واحد غير متوفر", "كتابان غير متوفرين",
                     "{n} كتب غير متوفرة", "{n} كتابًا غير متوفر"),
}


_GENITIVE = {
    "review": ("مراجعة واحدة", "مراجعتين", "{n} مراجعات", "{n} مراجعة"),
    "book": ("كتاب واحد", "كتابين", "{n} كتب", "{n} كتابًا"),
}


def count(n, kind, case=None):
    """'2 reviews' / 'مراجعتان' - the right Arabic form for the number.
    case='gen' gives the form used after a preposition, as in "based on"."""
    forms = (_GENITIVE.get(kind) if case == "gen" else None) or _COUNT_FORMS.get(kind)
    if not forms:
        return str(n)
    n = int(n)
    one, two, few, many = forms
    if n == 1:
        return one
    if n == 2:
        return two
    if 3 <= n % 100 <= 10:
        return few.format(n=n)
    return many.format(n=n)
