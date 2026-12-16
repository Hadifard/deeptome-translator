"""dtlayout.terms – words whose right translation depends on their neighbours or on the kind of document.

  * `pre`    : letters and numbers that a PDF printed without a space ('85EUR per 6hours', 'DeductibleEUR25') are
               parted before the translation: the model left them untranslated.
  * `money`  : '1,270,000 IRR', '0 IRR', '$ 25' – amounts are written by rule, never by the model.
  * `beside` : a value whose meaning comes from its label ('Visa Type | Single' = one entry, not «مجرد»).
  * `post`   : words that the model translates with the wrong meaning in insurance papers and forms
               ('policy' is «بیمه‌نامه» there, not «سیاست»)."""
from __future__ import annotations

import re
from typing import Optional

CURRENCY = {
    "fa": {"EUR": "یورو", "€": "یورو", "USD": "دلار آمریکا", "US$": "دلار آمریکا", "$": "دلار", "IRR": "ریال", "GBP": "پوند",
           "£": "پوند", "CHF": "فرانک سوئیس", "AED": "درهم امارات", "TRY": "لیر ترکیه", "PLN": "زلوتی", "CAD": "دلار کانادا"},
    "ar": {"EUR": "يورو", "€": "يورو", "USD": "دولار أمريكي", "US$": "دولار أمريكي", "$": "دولار", "IRR": "ريال إيراني",
           "GBP": "جنيه إسترليني", "£": "جنيه إسترليني", "AED": "درهم إماراتي", "CHF": "فرنك سويسري", "PLN": "زلوتي", "CAD": "دولار كندي"},
}
CODES = {"EUR", "USD", "IRR", "GBP", "CHF", "AED", "PLN", "CAD"}
_FA = str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹")
_UNIT = r"(?:hours?|hrs?|days?|weeks?|months?|years?|consecutive|minutes?|persons?|times?)"


def pre(t: str) -> str:
    t = re.sub(r"(?<![A-Za-z0-9])(\d[\d.,]*)(EUR|USD|IRR|GBP)\b", r"\1 \2", t)
    t = re.sub(r"(?<=[a-z])(EUR|USD|IRR|GBP)(?=\s?\d)", r" \1", t)
    t = re.sub(r"\b(EUR|USD|IRR|GBP)(?=\d)", r"\1 ", t)
    t = re.sub(r"(?<=\d)(?=(?:Rials?|Euros?|Dollars?|Pounds?)\b)", " ", t)
    return re.sub(rf"(?<![\w.])(\d+)({_UNIT})\b", r"\1 \2", t)


_WORDS = {"rial": "IRR", "rials": "IRR", "euro": "EUR", "euros": "EUR", "dollar": "$", "dollars": "$", "pound": "GBP",
          "pounds": "GBP"}


def money(text: str, lang: str, native_digits: bool = True) -> Optional[str]:
    """The translation of a text that is nothing but an amount, or None."""
    fm = re.fullmatch(r"\s*(?:([A-Z][A-Za-z]{1,9})\s+)?Form\s+(?:No\.?\s*)?(\d{1,5}[A-Z]?)\s*", text or "", re.I)
    if fm and lang in ("fa", "ar"):                            # 'DepED Form 137': the model made page numbers of it
        no = fm.group(2).translate(_FA) if native_digits and lang == "fa" and fm.group(2).isdigit() else fm.group(2)
        word = {"fa": "فرم", "ar": "نموذج"}[lang]
        return f"{word} {no}" + (f" ({fm.group(1)})" if fm.group(1) else "")
    tab = CURRENCY.get(lang)
    text = re.sub(r"(?<=[\d ])(rials?|euros?|dollars?|pounds?)\s*$", lambda m_: " " + _WORDS[m_.group(1).lower()], text or "",
                  flags=re.I)
    m = re.fullmatch(r"\s*(?:([€$£]|US\$|[A-Z]{3})\s*)?(\d[\d.,]*)\s*(?:([€$£]|[A-Z]{3}))?\s*", text or "")
    if not tab or not m or bool(m.group(1)) == bool(m.group(3)):
        return None
    name = tab.get(m.group(1) or m.group(3))
    if not name:
        return None
    n = m.group(2)
    if lang == "fa" and native_digits:
        n = re.sub(r"(?<=\d),(?=\d{3})", "٬", n).translate(_FA)
    return f"{n} {name}"


BESIDE = {"fa": [(r"\b(?:visa|entr(?:y|ies))\b", {"single": "یک‌بار ورود", "multiple": "چندبار ورود", "double": "دوبار ورود",
                                                   "single entry": "یک‌بار ورود", "multiple entry": "چندبار ورود"})],
          "ar": [(r"\b(?:visa|entr(?:y|ies))\b", {"single": "دخول واحد", "multiple": "دخول متعدد", "double": "دخولان"})]}


def beside(label: str, value: str, lang: str) -> Optional[str]:
    v = " ".join(value.lower().split()).strip(" .:")
    for rx, tab in BESIDE.get(lang, []):
        if re.search(rx, label or "", re.I) and v in tab:
            return tab[v]
    return None


_POST = {"fa": [
    (r"\bpolic(?:y|ies)\b", r"سیاست‌ها(?:ی)?(?![\u0600-\u06ff])", "بیمه‌نامه‌ها"),
    (r"\bpolicy\b", r"(?<![\u0600-\u06ff])سیاست(?![\u0600-\u06ff\u200c])", "بیمه‌نامه"),
    (r"\bpolicy\b", r"(?<![\u0600-\u06ff])این قانون(?![\u0600-\u06ff\u200c])", "این بیمه‌نامه"),
    (r"\binsured\b", r"(?<![\u0600-\u06ff])بیمه‌گذار(?![\u0600-\u06ff\u200c])", "بیمه‌شده"),
], "ar": [(r"\bpolicy\b", r"(?<![\u0600-\u06ff])السياسة(?![\u0600-\u06ff])", "الوثيقة"),
          (r"\bpolicy\b", r"(?<![\u0600-\u06ff])سياسة(?![\u0600-\u06ff])", "وثيقة")]}
INSURANCE = [False]                                            # set for every document: it is an insurance paper


def is_insurance(text: str) -> bool:
    t = text.lower()
    return len(re.findall(r"\binsur(?:ance|ed|er)\b", t)) >= 3 and "policy" in t


_THE = re.compile(r"\bthe(?!re|ir|irs|m\b|n\b|se\b|y\b|me|mes|mselves|or|ft|sis|ses|ology|olog|atre|ater|rap|rm|saur|ta\b|e\b|nce)([a-z]{3,})\b")


def unglue(t: str) -> str:
    """Words that the reader of pictures printed without a space ('Itis', 'totreatmentof', 'thetooth')."""
    t = re.sub(r"\b([Ii]t)(is|was|has)\b", r"\1 \2", t)
    t = re.sub(r"\bto([a-z]{4,})of\b", r"to \1 of", t)
    t = re.sub(r"\b([a-z]{4,}(?:ment|tion|ing|ance|ence|ity))(of|to|for|in|by)\b", r"\1 \2", t)
    t = _THE.sub(r"the \1", t)
    # (two sentences of a cell without a full stop between them: the model invents text for such a line)
    return re.sub(r"(?<=[a-z]) (?=(?:It is|It was|This is|Deduct?ible\b|Must be)\b)", ". ", t)


def post(src: str, out: str, lang: str) -> str:
    for code in CODES:                                         # a unit the model left in Latin: '۵۰ EUR'
        if code in out and lang in CURRENCY:
            out = re.sub(rf"\b{code}\s*(ZX\d+|[\d۰-۹][\d۰-۹.,٬]*)", r"\1 " + CURRENCY[lang][code], out)
            out = re.sub(rf"(?<=[\d۰-۹])\s*{code}\b", " " + CURRENCY[lang][code], out)
            out = re.sub(rf"^\s*{code}\b", CURRENCY[lang][code], out)      # (the number stands before the text)
    if not INSURANCE[0]:
        return out
    for rs, ro, new in _POST.get(lang, []):
        if re.search(rs, src, re.I):
            out = re.sub(ro, new, out)
    return out


def keep_initials(t: str) -> str:
    """A title in capitals is translated in small letters – but its abbreviation stays in capitals: 'THE LICENSED
    BUILDING PRACTITIONER (LBP) SCHEME' -> 'the licensed building practitioner (LBP) scheme'.  Test: the letters in
    the brackets are the first letters of the words in front of it."""
    out, pos = [], 0
    for m in re.finditer(r"\(([A-Z]{2,7})\)", t):
        ini = iter(w[0] for w in re.findall(r"[A-Z]+", t[:m.start()]))
        if all(c in ini for c in m.group(1)):
            out += [t[pos:m.start()].lower(), m.group()]
            pos = m.end()
    return "".join(out) + t[pos:].lower()
