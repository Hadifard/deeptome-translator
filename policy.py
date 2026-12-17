"""dtlayout.policy – per-document-type rules: what may be skipped and what must always be translated.

Rule for forms and brochures: *everything that contains words is translated*.  Text in table cells, text over a
picture, labels in a drawing and lines with dotted fill-in fields are the content of those documents, not
decoration.  Only real equations / code / URLs / numbers stay as they are (they were marked before this step)."""
from __future__ import annotations

import dataclasses
import re
from typing import Callable, Iterable

from .doctype import classify
from .features import document_features

WORDY = ("form", "brochure", "id_doc", "certificate")          # no formulas in these: translate every word
# reasons that are wrong for such documents (forms: underscores / dots count as "not letters" -> 'formula-like')
RELAX = {"formula-like", "text inside image", "figure label", "table", "figure (photo)", "caption"}
_WORD = re.compile(r"[^\W\d_]{3,}", re.UNICODE)


def kind_of(doc) -> str:
    try:
        return classify(document_features(doc, 4))[0]
    except Exception:                                          # noqa: BLE001
        return "article"


def apply_options(kind: str, opts):
    """Options for this kind: tables and pictures are not skipped for forms / brochures."""
    if hasattr(opts, "doc_kind"):
        opts = dataclasses.replace(opts, doc_kind=kind)        # (phrases and the built-in glossary depend on it)
    if kind in WORDY:
        # tables / figures are still DETECTED (their boxes limit where the translation may go); `relax` hands the
        # words inside them back to the translator
        # Capitalised words on a form are labels (Name, Date, Borrower), not names of persons: translate them
        return dataclasses.replace(opts, translate_captions=True, keep_names=False,
                                   bilingual_headings=False)       # no "(Original)" after a heading: it costs room
    return opts


LATE = {"margin note", "names of persons", "cover page", "running header / footer"}   # article heuristics


def _script(ch: str) -> str:
    o = ord(ch)
    if 0x0600 <= o <= 0x06FF or 0x0750 <= o <= 0x077F or 0xFB50 <= o <= 0xFEFF:
        return "arabic"
    if 0x0590 <= o <= 0x05FF:
        return "hebrew"
    if 0x0400 <= o <= 0x04FF:
        return "cyrillic"
    if 0x4E00 <= o <= 0x9FFF or 0x3040 <= o <= 0x30FF or 0xAC00 <= o <= 0xD7AF:
        return "cjk"
    if 0x0900 <= o <= 0x0DFF:
        return "indic"
    if o < 0x0250 or 0x1E00 <= o <= 0x1EFF:
        return "latin"
    return "other"


def _letters_by_script(t: str) -> dict:
    out: dict = {}
    for ch in t:
        if ch.isalpha():
            s = _script(ch)
            out[s] = out.get(s, 0) + 1
    return out


SRC_SCRIPT = {**dict.fromkeys(("fa", "ar", "ur"), "arabic"), **dict.fromkeys(("ru", "uk", "bg"), "cyrillic"),
              **dict.fromkeys(("zh", "ja", "ko"), "cjk"), "hi": "indic", "he": "hebrew", "el": "other"}


def keep_other_script(pages: Iterable[list], src_lang: str = "") -> int:
    """Rule: only the document's own language is translated.  A paragraph written (80 %+) in another script than the
    main script of the document (Persian lines in an English insurance form, Arabic stamps …) is already for its
    reader: it stays exactly as it is.  Returns the number of paragraphs kept."""
    pages = [list(v) for v in pages]
    tot: dict = {}
    for v in pages:
        for p in v:
            if getattr(p, "skip", None):
                continue
            for s, k in _letters_by_script(p.text).items():
                tot[s] = tot.get(s, 0) + k
    if not tot:
        return 0
    main = max(tot, key=tot.get)
    own = SRC_SCRIPT.get(src_lang, "latin") if src_lang else ""
    if own and own != main and tot.get(own, 0) >= 0.15 * sum(tot.values()):
        main = own                                         # (bilingual: the language of the job is the main one)
    elif not own and tot[main] < 0.5 * sum(tot.values()):
        return 0                                           # (a bilingual document: no main script)
    n = 0
    for v in pages:
        for p in v:
            if getattr(p, "skip", None):
                continue
            c = _letters_by_script(p.text)
            al = sum(c.values())
            if al < 6:
                continue
            other = max(c, key=c.get)
            if other != main and other != "other" and c[other] >= 0.8 * al:
                # 4.4: it keeps its ORIGINAL letters (typed again, its numbers changed places); what the erasing next
                # to it takes away is put back from the original page (moves.restore_lost)
                p.as_is = True
                p.skip = "another language (kept as it is)"
                n += 1
    return n


_NAME_LABEL = re.compile(r"\b(?:(?:first|last|given|family|middle|full|maiden|father'?s?|mother'?s?)\s*name|surname|"
                         r"name|nom|prénom|apellidos?|nombre|vorname|nachname|cognome)\b\s*[:：]?\s*$", re.I)
_CAPS_VALUE = re.compile(r"[A-ZÀ-ÞĀ-Ž][A-ZÀ-ÞĀ-Ž'’\-.]*(?:\s+[A-ZÀ-ÞĀ-Ž][A-ZÀ-ÞĀ-Ž'’\-.]*){0,4}")


_COMPANY_END = re.compile(r"(?:\b(?:Co|Company|Inc|Ltd|LLC|GmbH|Corp|Corporation|Group|PLC|AG|SpA|Limited|"
                          r"Holding|Holdings)\.?|S\.A\.|B\.V\.)\s*$", re.I)


_CALL_WORD = re.compile(r"(?:get|follow|find|join|visit|contact|call|connect|share|like|learn|see|read|our|your|we|"
                        r"more|about|how|what|where|why|who|new|coming|download|subscribe|thank)\b", re.I)


def _icons_row(r, logos) -> bool:
    """Three or more small pictures of about one size in one row: icons (social networks, features), no logo."""
    h = r[3] - r[1]
    return sum(1 for q in logos if abs((q[1] + q[3]) / 2 - (r[1] + r[3]) / 2) < 0.6 * h
               and 0.4 * h < q[3] - q[1] < 2.5 * h) >= 3


def attach_rows(page, paras: list) -> list:
    """Rule 7.7: the rows 'title … dots … number' of the page (dtlayout.lists), each tied to the block of its title.
    Title, dots and number that came as ONE block are taken apart: only the title is text to translate."""
    from . import lists
    rows = lists.leader_rows(page)
    inside: dict = {}                                          # how many rows every block covers (a whole list may have
    for p in paras:                                            # been taken for ONE block)
        inside[id(p)] = sum(p.bbox[0] - 1 <= (r.title[0] + r.title[2]) / 2 <= p.bbox[2] + 1
                            and p.bbox[1] - 1 <= (r.title[1] + r.title[3]) / 2 <= p.bbox[3] + 1 for r in rows)
    for r in rows:
        tb = r.title
        cx, cy = (tb[0] + tb[2]) / 2, (tb[1] + tb[3]) / 2
        hit = [p for p in paras if p.bbox[0] - 1 <= cx <= p.bbox[2] + 1 and p.bbox[1] - 1 <= cy <= p.bbox[3] + 1
               and (getattr(p, "row", None) is None or getattr(p, "row", None) is False)]
        if not hit:
            continue
        p = min(hit, key=lambda q: (q.bbox[2] - q.bbox[0]) * (q.bbox[3] - q.bbox[1]))
        if p.n_lines > 1 or inside.get(id(p), 0) > 1:           # several rows in one block: every row its own block
            import copy
            q = copy.copy(p)
            p.skip = "contents rows (taken apart)"
            p.row = False
            q.row = None
            paras.append(q)
            p = q
        if p.text.strip() != r.text.strip() or p.n_lines != 1:
            import sys
            Run = sys.modules[type(p).__module__].Run
            st = next((x for x in (getattr(p, "runs", None) or []) if x.text.strip()), None)
            p.runs = [Run(r.text, r.size, st.bold if st else p.bold, st.italic if st else p.italic, r.color, False, "",
                          st.font if st else p.font)]
            p.text, p.size, p.n_lines = r.text, r.size, 1
        p.bbox = tb
        p.erase = [tb]
        p.align, p.heading = "left", False
        if p.skip and not str(p.skip).startswith("machine"):
            p.skip = None
        p.row = r
        r.para = p
    return [r for r in rows if getattr(r, "para", None) is not None]


def keep_products(paras: list, rows: list) -> set:
    """Rule 3.3: names of products and brands stay in the original language (dtlayout.names).  Entries of product
    lists are marked skip; the returned names are kept in running text too."""
    from . import lists, names
    found: set = set()
    blocks = [(p.bbox, p.size, p.text) for p in paras if p.text.strip() and getattr(p, "row", None) is None]
    groups = []
    for x in sorted({round(r.x1) for r in rows}):
        g = [r.para for r in rows if round(r.x1) == x]
        if g:
            groups.append(g)
    ones = [p for p in paras if getattr(p, "n_lines", 1) == 1 and not p.skip and getattr(p, "row", None) is None
            and p.text.strip() and not re.search(r"[:]\s*$", p.text)]
    groups += [[ones[i] for i in g] for g in lists.columns([p.bbox for p in ones], 4)]
    for g in groups:
        top = min(g, key=lambda p: p.bbox[1])
        head = names.heading_above(top.bbox, blocks, top.size)
        if not names.product_list([p.text for p in g], head):
            continue
        for p in g:
            t = " ".join(p.text.split())
            if names.title_case(t) and not names.is_common(t):
                p.skip = PRODUCT
                p.kept_name = True
                found.add(t)
    for p in paras:
        if p.skip and p.skip != PRODUCT:
            continue
        for t in names.marked_names(p.text):
            found.add(t)
    return found


def list_swap_zones(paras: list, rows: list, page) -> list:
    """Rule 9.1 for lists: two list columns side by side change places in a right-to-left translation (the first column
    stands at the right).  Returns zones like book_translator.column_swap_zones: (y0, y1, gutter x, left, right,
    shift).  Only whole lists: contents rows and columns of product names."""
    from . import lists
    cols = []                                              # (x0, y0, x1, y1) of every list column
    for x in sorted({(round(r.x0), round(r.x1)) for r in rows}):
        g = [r for r in rows if (round(r.x0), round(r.x1)) == x]
        if len(g) >= 3:
            cols.append((g[0].x0, min(r.title[1] for r in g), g[0].x1, max(r.title[3] for r in g)))
    known = [(c[0], c[2]) for c in cols]
    ones = [p for p in paras if getattr(p, "kept_name", False) and getattr(p, "row", None) is None]
    for g in lists.columns([p.bbox for p in ones], 4):
        bs = [ones[i].bbox for i in g]
        x0 = min(b[0] for b in bs)
        x1 = max([b[2] for b in bs] + [k1 for k0, k1 in known if abs(k0 - x0) <= 2])
        cols.append((x0, min(b[1] for b in bs), x1, max(b[3] for b in bs)))
    out, used = [], set()
    for i, a in enumerate(cols):
        for j, b in enumerate(cols):
            if i == j or i in used or j in used or b[0] <= a[2]:
                continue
            ov = min(a[3], b[3]) - max(a[1], b[1])
            if ov < 0.6 * min(a[3] - a[1], b[3] - b[1]) or any(c is not a and c is not b and c[0] >= a[2] and c[2] <= b[0]
                                                               and min(c[3], a[3]) > max(c[1], a[1]) for c in cols):
                continue
            y0, y1, gx = min(a[1], b[1]) - 2, max(a[3], b[3]) + 2, (a[2] + b[0]) / 2
            if any(p.bbox[0] < gx < p.bbox[2] and p.bbox[1] < y1 - 2 and p.bbox[3] > y0 + 2 and p.text.strip()
                   for p in paras):
                continue
            used |= {i, j}
            out.append((y0, y1, gx, max(page.rect.x0, a[0] - 8), min(page.rect.x1, b[2] + 8), b[0] - a[0]))
    return out


PRODUCT = "name of a product (kept as it is)"


def _keep(p, retype: bool, why: str) -> None:
    if retype:
        p.as_is = True                     # (a page whose letters were removed: the text is typed again as it is)
    else:
        p.skip = why


_LOGIC_WORD = re.compile(r"(yes|no|y|n|true|false|if|else|then|and|or|not|n/a|yes\s*/\s*no|y\s*/\s*n)[\s.:?!]*", re.I)


def keep_logic_words(paras: list, retype: bool = False) -> int:
    """Rule (flow charts, algorithms, decision tables, yes/no columns): a block that is ONLY a branch / condition
    word – YES, NO, TRUE, FALSE, IF, ELSE, THEN, AND, OR, N/A – is a label of the diagram, not a sentence: it stays
    as it is (a model turns 'YES' into a colloquial word and leaves 'NO' alone, so the chart reads inconsistently)."""
    n = 0
    for p in paras:
        if getattr(p, "skip", None) and p.skip != "figure label" or getattr(p, "as_is", False):
            continue
        if not p.text.strip().isupper() and re.search(r"[:;–—-]", p.text):
            continue                                       # ('And:' / '- or -' between two paragraphs is running text)
        if getattr(p, "n_lines", 1) == 1 and _LOGIC_WORD.fullmatch(" ".join(p.text.split())):
            if p.skip == "figure label":
                continue                                       # (already kept)
            _keep(p, retype, "branch / condition word (kept as it is)")
            n += 1
    return n


def keep_company_names(paras: list, logos: list, retype: bool = False) -> int:
    """Rule: logos and the company names written under or beside them are not translated ('Saman Insurance',
    'DAY INSURANCE CO.').  A short block (1–5 words, every word capitalised) that touches a logo picture, or that
    ends with a company word (Co., Inc., Ltd, Group, Insurance …) and has no lower-case-only word, is kept."""
    n = 0
    for p in paras:
        if getattr(p, "skip", None) or getattr(p, "as_is", False):
            continue
        t = " ".join(p.text.split())
        ws = re.findall(r"[^\W\d_][\w'’.&-]*", t)
        if re.search(r"[a-z]/[A-Z]", t):                       # 'Profession/Business Position/Company.': labels of a form
            continue
        from .phrases import TABLES, key
        if any(key(t) in tb for tb in TABLES.values()):         # 'Covers', 'Total': a known label, not a brand
            continue
        if not 1 <= len(ws) <= 5 or not all(w[0].isupper() for w in ws if len(w) > 2):
            continue
        x0, y0, x1, y1 = p.bbox
        # 4.5: 'Date of Application' + ':' on the same row is a label of a form, even right under the logo
        if t.rstrip().endswith(":") or _colon_after(p, paras):
            continue
        near = [r for r in logos if not (x1 < r[0] - 25 or x0 > r[2] + 25 or y1 < r[1] - 25 or y0 > r[3] + 25)]
        # a line over a row of icons ('Get Social' above four network signs) is their heading, not a brand
        if len(near) >= 2 or _CALL_WORD.match(t) or any(_icons_row(r, logos) for r in near):
            near = []
        if near or _COMPANY_END.search(t):
            _keep(p, retype, "logo / company name (kept as it is)")
            n += 1
    return n


def mark_right_flush(paras: list) -> int:
    """Rule: one-line blocks stacked on each other that share their RIGHT edge but not their left edge are one
    right-aligned group ('SALARY LOAN' over 'APPLICATION FORM' at the right of a banner).  Each is marked
    p.flush_right: the translation keeps that right edge, so the lines stay flush as in the original."""
    n = 0
    live = [p for p in paras if not getattr(p, "skip", None) and p.text.strip() and getattr(p, "n_lines", 1) == 1]
    for p in live:
        x0, y0, x1, y1 = p.bbox
        h = max(1.0, y1 - y0)
        for q in live:
            if q is p:
                continue
            a0, b0, a1, b1 = q.bbox
            if abs(a1 - x1) <= 1.5 and abs(a0 - x0) > 4 and min(abs(b0 - y1), abs(y0 - b1)) < 1.2 * h \
                    and abs(q.size - p.size) < 0.6:
                p.flush_right = True
                n += 1
                break
    return n


def keep_addresses(paras: list) -> int:
    """A postal address is kept letter for letter ('8th Floor 111 Paseo de Roxas Bldg. / Corner Legaspi St., …'): nobody
    finds a translated one.  Test: a number, three address words, hardly any other small words, no sentence."""
    n = 0
    for p in paras:
        t = " ".join((p.text or "").split())
        if p.skip or not re.search(r"\d", t) or len(t) > 160 or len(set(m.lower() for m in _ADDRESS.findall(t))) < 3:
            continue
        low = [w for w in re.findall(r"\b[a-z]{3,}\b", t) if w not in ("and", "near", "the")]
        if len(low) <= 1 and ":" not in t:
            p.skip = "address (kept as it is)"
            n += 1
    return n


def join_name_parts(paras: list) -> int:
    """The reader parts a name at a wide blank: 'Insured's name & Surname: ZAHRA' | 'SHAMS AKHTARI'.  The rest of the name
    (capitals, same row, close behind) belongs to its label."""
    from .phrases import NAME_LABEL
    n = 0
    live = [p for p in paras if not getattr(p, "skip", None) and getattr(p, "runs", None) and p.n_lines == 1]
    for p in live:
        m = re.match(r"(.{2,40}?):\s*([A-Z][A-Z .'-]+)$", p.text.strip())
        if not m or not NAME_LABEL.search(m.group(1)):
            continue
        for q in live:
            t = q.text.strip()
            if q is p or getattr(q, "skip", None) or t.upper() != t or not re.fullmatch(r"[A-Z][A-Z .'-]+", t):
                continue
            if 0 <= q.bbox[0] - p.bbox[2] <= 3.5 * p.size \
                    and min(p.bbox[3], q.bbox[3]) - max(p.bbox[1], q.bbox[1]) > 0.6 * (q.bbox[3] - q.bbox[1]):
                _absorb(p, q)
                p.n_lines = 1
                q.skip = "merged into the name before it"
                n += 1
                break
    return n


def keep_name_values(paras: list, retype: bool = False) -> int:
    """Rule for forms and tables: the value beside a name label ('First Name | HADI', 'Surname | SARHANGI FARD') is
    the name of a person written in capitals: it is kept as it is (a model would translate 'HADI' as a word)."""
    n = 0
    live = [p for p in paras if not getattr(p, "skip", None) and p.text.strip()]
    for p in live:
        if not _NAME_LABEL.search(p.text.strip()):
            continue
        x0, y0, x1, y1 = p.bbox
        best, bd = None, 1e9
        for q in live:
            if q is p:
                continue
            a0, b0, a1, b1 = q.bbox
            ov = min(y1, b1) - max(y0, b0)
            if ov < 0.5 * min(y1 - y0, b1 - b0):
                continue
            d = a0 - x1 if a0 >= x1 - 2 else (x0 - a1 if a1 <= x0 + 2 else None)
            if d is None or d > 250:
                continue
            if d < bd:
                best, bd = q, d
        if best is not None and _CAPS_VALUE.fullmatch(best.text.strip()):
            _keep(best, retype, "name of a person (kept as it is)")
            n += 1
    return n


def relax(paras: Iterable, kind: str, late: bool = False) -> int:
    """Give blocks that were skipped by a wrong reason back to the translator.  Returns how many."""
    for p in paras:                                        # '-or-' alone on a line was taken for a formula
        if p.skip == "formula-like" and re.fullmatch(r"[-–—\s(]*(?:and|or|and\s*/\s*or)[-–—:)\s]*", p.text, re.I):
            p.skip = None
            if not getattr(p, "runs", None):
                import sys
                p.runs = [sys.modules[type(p).__module__].Run(p.text, p.size, p.bold, p.italic, p.color)]
    if kind not in WORDY:
        # articles / manuals: the words in table cells are translated too (numbers-only cells are never touched);
        # the cell rules of dtlayout.cells keep them inside their cells
        n = 0
        for p in paras:
            if p.skip == "table" and not late and len(_WORD.findall(p.text)) >= 1:
                p.skip = None
                n += 1
        return n
    n = 0
    for p in paras:
        sk = str(p.skip or "")
        ok = sk in LATE or sk.startswith("front matter") if late else (sk in RELAX or sk.startswith("figure"))
        if sk and ok and len(_WORD.findall(p.text)) >= 1:
            p.skip = None
            if not getattr(p, "runs", None):                   # a line that was taken for a formula has no runs: one run of its text
                import sys
                Run = sys.modules[type(p).__module__].Run      # (the module that defined Para, whatever its name)
                p.runs = [Run(p.text, p.size, p.bold, p.italic, p.color)]
            n += 1
    return n


def prepare(doc, opts, log: Callable[[str], None]):
    kind = kind_of(doc)
    from . import typo
    typo.ACTIVE = kind in WORDY
    log(f"Document type (dtlayout): {kind}.")
    return kind, apply_options(kind, opts)


def _same_sentence(p, q) -> bool:
    """The block under a drop-cap line goes on with the same sentence (no full stop at the end of the first line)."""
    t = (p.text or "").rstrip()
    return bool(t) and not re.search(r"[.!?…:;»”\"')\]]$", t) and bool(q.runs) and bool(getattr(p, "runs", None))


# a link word that stands alone between two paragraphs ('-or-', 'And:') is never glued to one of them
# 4.4: a bullet or a number begins an entry of a list: it is never glued to the entry above
_ENTRY = re.compile(r"\s*(?:[•▪●◦■▸►‣›»⦁⁃∙➢➤❖✓✔✗–]|\(?\d{1,2}[.)]|\(?[a-zA-Z]\))\s")
# 'Website: www…', 'Fax No.: 751-8004' under an address: lines of their own
_LABELLED = re.compile(r"\s*(?:web ?site|e-?mail|fax|tel|telephone|phone|mobile|cell|hotline|url)\b[^:]{0,14}:", re.I)
_ADDRESS = re.compile(r"\b(?:floor|bldg|building|street|st\.|avenue|ave\.?|road|rd\.|village|city|suite|p\.? ?o\.? box|"
                      r"corner|blvd|highway|barangay|brgy|district)(?![a-z])", re.I)
_LINK = re.compile(r"[-–—\s(]*(?:and|or|and\s*/\s*or)[-–—:)\s]*", re.I)


def _absorb(p, q, ocr: bool = False) -> None:
    """q (the lines under the drop-cap line) becomes a part of p: one paragraph, one translation.
    ocr (4.5): a scan guesses each line's size on its own (a short last line looks smaller): the lines of one
    paragraph all take its size and colour."""
    if ocr:
        for r in q.runs:
            if abs(r.size - p.size) <= 0.3 * p.size and not getattr(r, "va", ""):
                r.size = p.size
                r.color = p.color
    last = p.runs[-1]
    hy = re.search(r"[A-Za-zÀ-ɏ]-$", last.text) and re.match(r"\s*[a-z]", q.runs[0].text)
    if hy:
        last.text = last.text[:-1]                              # 'spe-' + 'cies' = 'species'
        p.text = p.text.rstrip()[:-1] + q.text.lstrip()
    else:
        last.text = last.text.rstrip() + " "
        p.text = p.text.rstrip() + " " + q.text.lstrip()
    p.runs.extend(q.runs)
    p.erase = list(getattr(p, "erase", None) or []) + list(getattr(q, "erase", None) or [])
    p.bbox = (min(p.bbox[0], q.bbox[0]), min(p.bbox[1], q.bbox[1]), max(p.bbox[2], q.bbox[2]), max(p.bbox[3], q.bbox[3]))
    p.n_lines += q.n_lines
    q.skip = "merged into the drop-cap paragraph"


def join_broken_sentences(paras, ocr: bool = False) -> int:
    """Forms / brochures: a sentence whose first line became a block of its own (centred lines with other left
    edges: 'THIS IS A COMPUTER-GENERATED DOCUMENT AND IT DOES NOT' | 'REQUIRE A SIGNATURE …') is joined again.
    Rule: the upper block has 6+ words and no closing punctuation; the lower one starts right under it (gap below
    0.8 line), in the same column (centres or edges close), with the same size, colour and script."""
    n = 0
    live = sorted([p for p in paras if not getattr(p, "skip", None) and getattr(p, "runs", None)],
                  key=lambda p: (p.bbox[1], p.bbox[0]))
    for i, p in enumerate(live):
        item = bool(_ENTRY.match(p.text))                      # a list entry: its second line hangs under the text
        if getattr(p, "skip", None) or len(p.text.split()) < (4 if item else 6) or not _same_sentence(p, p):
            continue
        for q in live[i + 1:]:
            if getattr(q, "skip", None) or q is p:
                continue
            if not _same_sentence(p, p):
                break                                          # (the sentence is complete now)
            gap = q.bbox[1] - p.bbox[3]
            lh = max(p.size, q.size)
            if gap > 0.8 * lh:
                break
            # (the boxes of scanned lines overlap: 4.5 - a scanned line's box is up to twice its pitch, so the next
            #  line may start 0.8 line above the bottom of this one)
            if gap < -0.4 * lh and not (ocr and q.bbox[1] > p.bbox[3] - 1.3 * lh and q.bbox[1] > p.bbox[1] + 0.5 * lh):
                continue
            if ocr and p.align != "center" and q.bbox[0] - p.bbox[0] > 1.2 * lh and q.bbox[0] - p.bbox[0] < 5 * lh \
                    and not item and q.text.lstrip()[:1].isupper() and abs(p.bbox[0] + p.bbox[2] - q.bbox[0] - q.bbox[2]) > 2 * lh:
                break                                          # an indented line begins the next paragraph
            if _LINK.fullmatch(q.text) or _ENTRY.match(q.text) or _LABELLED.match(q.text):
                break
            if q.text.rstrip().endswith(":") or _colon_after(q, paras) or _colon_after(p, paras) \
                    or re.match(r"\s*[A-Z][^\s:]*(?:\s+[^\s:]+){0,2}\s*:\s", q.text):   # 'Contact Number: 0998 …'
                break                                          # 4.5: 'Area Supervisor Name:' is a field of its own
            if _two_labels(p, q):
                break                                          # 4.5: '… printed name / Date' | 'Co-maker 2': two labels
            cp, cq = (p.bbox[0] + p.bbox[2]) / 2, (q.bbox[0] + q.bbox[2]) / 2
            same_col = abs(cp - cq) < 2 * lh or abs(p.bbox[0] - q.bbox[0]) < lh or abs(p.bbox[2] - q.bbox[2]) < lh
            if item and 0 < q.bbox[0] - p.bbox[0] < 3 * lh and q.text.lstrip()[:1].islower():
                same_col = True
            if ocr and p.n_lines == 1 and 0 < p.bbox[0] - q.bbox[0] < 4 * lh and p.bbox[2] - p.bbox[0] > 15 * lh:
                same_col = True                                # the indented first line of a paragraph
            sp, sq = _letters_by_script(p.text), _letters_by_script(q.text)
            # 4.5: a scan reads each line's ink a little lighter or darker (#6e6e6e / #6a6a6a): near colours are one
            if not same_col or abs(p.size - q.size) > (max(0.6, 0.25 * lh) if ocr else 0.6) \
                    or not _same_color(getattr(p, "color", None), getattr(q, "color", None), 48 if ocr else 0) \
                    or not sp or not sq or max(sp, key=sp.get) != max(sq, key=sq.get) or getattr(q, "heading", False) \
                    or bool(getattr(p, "bold", False)) != bool(getattr(q, "bold", False)):
                if ocr and same_col:
                    break                                      # 4.5: never skip the next line and take a later one
                continue
            _absorb(p, q, ocr)
            q.skip = "merged into the sentence above"
            n += 1
    return n


def unoverlap_rows(paras) -> int:
    """A page read by OCR (4.5): the box of a scanned line is taller than its letters (up to twice the line pitch),
    so the boxes of paragraphs under each other overlap and a longer translation was written over the next one.
    Where two paragraphs share their columns and overlap in height, the border goes to the middle of the overlap."""
    n = 0
    live = sorted([p for p in paras if not getattr(p, "skip", None)], key=lambda p: (p.bbox[1], p.bbox[0]))
    for i, p in enumerate(live):
        for q in live[i + 1:]:
            if q.bbox[1] >= p.bbox[3]:
                break
            x_ov = min(p.bbox[2], q.bbox[2]) - max(p.bbox[0], q.bbox[0])
            if x_ov < 0.3 * min(p.bbox[2] - p.bbox[0], q.bbox[2] - q.bbox[0]):
                continue                                       # (side by side: no border between them)
            if q.bbox[1] <= p.bbox[1] + 0.2 * (p.bbox[3] - p.bbox[1]) / max(1, p.n_lines):
                continue                                       # (the same row)
            mid = (q.bbox[1] + p.bbox[3]) / 2
            p.bbox = (p.bbox[0], p.bbox[1], p.bbox[2], mid)
            q.bbox = (q.bbox[0], mid, q.bbox[2], q.bbox[3])
            n += 1
    return n


def _rgb(c):
    if isinstance(c, str) and re.fullmatch(r"#[0-9a-fA-F]{6}", c):
        return tuple(int(c[k:k + 2], 16) for k in (1, 3, 5))
    if isinstance(c, int):
        return ((c >> 16) & 255, (c >> 8) & 255, c & 255)
    if isinstance(c, (tuple, list)) and len(c) == 3:
        return tuple(int(v * 255) if isinstance(v, float) and v <= 1 else int(v) for v in c)
    return None


def _same_color(a, b, tol: int = 0) -> bool:
    """Equal colours, or (tol > 0: a scanned page) colours no channel of which differs by more than `tol`."""
    if a == b:
        return True
    ra, rb = _rgb(a), _rgb(b)
    return bool(tol and ra and rb and max(abs(x - y) for x, y in zip(ra, rb)) <= tol)


def _two_labels(p, q) -> bool:
    """'Signature over printed name / Date' over 'Co-maker 2': the upper ends with a Capitalised word, the lower is a
    short Capitalised label - two fields, not one sentence (4.5)."""
    lw = (p.text.split() or [""])[-1]
    return (len(q.text.split()) <= 3 and q.text[:1].isupper() and not q.text.isupper() and lw[:1].isupper()
            and not p.text.isupper() and not re.search(r"[,\-–]$", p.text.rstrip()))


def _colon_after(p, paras) -> bool:
    """A block followed on its row by a ':' of its own ('Date of Birth' … ':'): a label of a form (4.5)."""
    x0, y0, x1, y1 = p.bbox
    ym = (y0 + y1) / 2
    row = [q for q in paras if q is not p and q.bbox[1] < ym < q.bbox[3] and q.bbox[0] >= x1 - 2]
    for q in sorted(row, key=lambda q: q.bbox[0]):      # the nearest block to the right on the row
        return q.text.strip().startswith(":")
    return False


def join_centred_stack(paras) -> int:
    """Rule (flow charts, boxes, captions): the lines of ONE centred text ('Does the work need' / 'a building
    consent?' inside a box) come as blocks of their own; translated one by one they overlap.  One-line blocks
    that are stacked closely (gap below 0.6 line), share their centre (within 3 pt), size, colour and script, where the
    upper one has no closing punctuation, are one paragraph again."""
    n = 0
    live = sorted([p for p in paras if not getattr(p, "skip", None) and getattr(p, "runs", None)
                   and (not getattr(p, "heading", False) or p.bbox[2] - p.bbox[0] < 12 * p.size)],
                  key=lambda p: (p.bbox[1], p.bbox[0]))
    for i, p in enumerate(live):
        if getattr(p, "skip", None) or p.n_lines > 2:
            continue
        for q in live[i + 1:]:
            if getattr(q, "skip", None) or q is p:
                continue
            lh = max(p.size, q.size)
            gap = q.bbox[1] - p.bbox[3]
            if re.search(r"[.!?:;。]\s*$", p.text) or (len(p.text.split()) < 2 and (       # 'Outstanding / Balance'
                    gap > 0.25 * lh or abs(p.bbox[0] + p.bbox[2] - q.bbox[0] - q.bbox[2]) > 3
                    or any(r is not p and r is not q and -0.3 * lh < r.bbox[1] - q.bbox[3] < 0.5 * lh
                           and abs(r.bbox[0] + r.bbox[2] - q.bbox[0] - q.bbox[2]) < 6 for r in live))):
                break
            if gap > 0.6 * lh:
                break
            if gap < -0.3 * lh or q.n_lines > 2 or _LINK.fullmatch(q.text) or _ENTRY.match(q.text):
                continue
            # 4.5: labels of a form under each other ('Employee Number' / 'Employment Status'): flush LEFT (same left
            # edge, other widths) or each followed by its ':' on its row - separate fields, never one sentence
            if (abs(p.bbox[0] - q.bbox[0]) <= 1.5 and abs(p.bbox[2] - q.bbox[2]) > 1.5) \
                    or _colon_after(p, paras) or _colon_after(q, paras) or (len(p.text.split()) >= 3 and _two_labels(p, q)):
                continue
            cp, cq = (p.bbox[0] + p.bbox[2]) / 2, (q.bbox[0] + q.bbox[2]) / 2
            sp, sq = _letters_by_script(p.text), _letters_by_script(q.text)
            if abs(cp - cq) > 3 or abs(p.size - q.size) > 0.6 or getattr(p, "color", None) != getattr(q, "color", None) \
                    or not sp or not sq or max(sp, key=sp.get) != max(sq, key=sq.get):
                continue
            _absorb(p, q)
            q.skip = "merged into the centred text above"
            p.align = "center"
            n += 1
    return n


def fix_dropcaps(paras):
    """A drop cap ('W' of 'We all love…' at 44 pt) was read as a word of its own: 'W e all love'.  The letter joins its
    word and takes the size of the text, so the translation neither keeps a giant Latin letter nor leaves a gap."""
    import re
    for p in paras:
        rs = getattr(p, "runs", None) or []
        if len(rs) < 2 or p.skip:
            continue
        a = rs[0]
        k = 1
        while k < len(rs) and not rs[k].text.strip() and rs[k].size >= a.size * 0.9:
            k += 1                                         # (the blank after the big letter)
        if k >= len(rs):
            continue
        b = rs[k]
        if not (len(a.text.strip()) == 1 and a.text.strip().isalpha() and a.size >= 2.2 * b.size
                and re.match(r"\s*[a-z]", b.text)):
            continue
        p.dropcap = (a.size, a.color)                    # the translation may draw it again as a box (non-Latin scripts)
        a.text, a.size, a.bold, a.italic, a.color =a.text.strip(), b.size, b.bold, b.italic, b.color
        a.text += b.text.lstrip()                         # one run: the letter and its word are one piece of text
        a.va, a.font = b.va, b.font or a.font
        a.parts, a.img, a.mono, a.bbox = b.parts, b.img, b.mono, b.bbox      # (the big letter's own marks go)
        del rs[1:k + 1]
        p.text = re.sub(r"^(\S)\s+(?=[a-z])", r"\1", p.text, count=1)
        # the box is that of the text lines, not that of the drop cap (the letter itself stays in `erase`)
        boxes = [e for e in (getattr(p, "erase", None) or []) if e[3] - e[1] < 2.0 * b.size]
        if boxes and p.n_lines == 1:
            p.bbox = (min(e[0] for e in boxes), min(e[1] for e in boxes),
                      max(e[2] for e in boxes), max(e[3] for e in boxes))
        if p.n_lines <= 2:                                 # the next lines of the sentence are a block of their own
            near = [q for q in paras if q is not p and not q.skip and q.bbox[1] > p.bbox[3] - 1
                    and q.bbox[1] < p.bbox[3] + 1.5 * b.size
                    and min(q.bbox[2], p.bbox[2]) - max(q.bbox[0], p.bbox[0]) > 0.5 * (p.bbox[2] - p.bbox[0])]
            if near:
                q = min(near, key=lambda q: q.bbox[1])
                p.dc_edge = max(p.bbox[2], q.bbox[2])       # the right edge of the text column
                if _same_sentence(p, q):
                    _absorb(p, q)                           # one sentence is translated as one piece
                else:
                    q.dc_follow = True


def contact_lines(paras: list) -> int:
    """A contact block ('Building Performance / www… / Phone number: … / info@…') is ONE thing: its web and e-mail lines
    are not translated, but in a right-to-left translation they stand at the same edge as the translated lines."""
    n = 0
    stack = [p for p in paras if getattr(p, "n_lines", 1) == 1 and p.text.strip()]
    link = [p for p in stack if str(p.skip or "").startswith("URL") and not getattr(p, "rot", 0)]
    near = lambda a, b: (abs(a.bbox[0] - b.bbox[0]) < 2 and abs(a.size - b.size) < 0.6                    # noqa: E731
                         and max(a.bbox[1], b.bbox[1]) - min(a.bbox[3], b.bbox[3]) < 0.9 * a.size)
    moved = True
    while moved:                                               # from line to line through the whole block
        moved = False
        for q in link:
            if not getattr(q, "kept_name", False) and any(
                    p is not q and (not p.skip or getattr(p, "kept_name", False)) and near(p, q) for p in stack):
                q.kept_name = moved = True
                n += 1
    return n
