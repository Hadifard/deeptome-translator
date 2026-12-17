"""dtlayout.names – which words are NAMES and stay as they are (rule 3.3: products, brands, programs).

A model turns 'Monarch' into «پادشاه» and 'Neptune' into «نپتون».  Signs that a block is the name of a product:
  1. ™ / ® behind it;
  2. it is an entry of a product list: a contents list or a column of 4+ short lines in Title Case whose nearest
     heading above speaks of products, models, brands, kits …;
  3. it has the spelling of a trade name: a capital inside the word (AnyMath, OpticAware, MathBuilders).
Names found this way are kept everywhere in the document (the program's Protector asks `spans`)."""
from __future__ import annotations

import re
from typing import Iterable, List, Sequence, Set, Tuple

PRODUCT_HEAD = re.compile(r"\b(products?|models?|brands?|product\s+line|range|kits?|games?|apps?|software|titles|"
                          r"toys|devices?|accessories|produkte?|marken|modelle|produits?|marques|productos?|marcas|"
                          r"prodotti|produtos)\b", re.I)
_SMALL = {"a", "an", "the", "of", "and", "or", "for", "with", "in", "on", "to", "by", "no", "from", "at", "&", "ed."}
_TRADE = re.compile(r"\b(?:[A-Z][a-z]+(?:[A-Z][a-z]+)+|[A-Z]{3,}[a-z]+\b)\b")
_MARKED = re.compile(r"((?:[A-Z][\w'’&.-]*\s+){0,4}[A-Z][\w'’&.-]*)\s*[™®]")
# short lines that look like list entries but are words of every contents page
COMMON = set("""introduction contents index preface appendix glossary references overview summary chapter section about us
contact information ordering order form terms conditions warranty shipping returns customer service welcome letter
how to key legend notes general new revised coming soon""".split())


def title_case(t: str) -> bool:
    """'Reach & Match Light Kit', 'Memory Puzzles: Shapes', 'Monarch' – every real word starts with a capital."""
    ws = re.findall(r"[^\W\d_][\w'’.-]*", t)
    if not 1 <= len(ws) <= 9 or t.rstrip().endswith((".", "!", "?", ";", ",")) and not t.rstrip().endswith("ed."):
        return False
    big = [w for w in ws if w.lower() not in _SMALL]
    cap = [w for w in big if w[0].isupper()]
    return bool(cap) and ws[0][0].isupper() and len(cap) >= len(big) - (1 if len(big) >= 2 else 0)


def is_common(t: str) -> bool:
    ws = [w.lower() for w in re.findall(r"[^\W\d_]+", t)]
    return bool(ws) and all(w in COMMON or w in _SMALL for w in ws)


def product_list(titles: Sequence[str], heading: str) -> bool:
    """Is this list a list of product names?  (rule 2 of the module text)"""
    if len(titles) < 4 or not PRODUCT_HEAD.search(heading or ""):
        return False
    return sum(title_case(t) for t in titles) >= 0.8 * len(titles)


def heading_above(box, blocks: Iterable[Tuple[tuple, float, str]], size: float) -> str:
    """The text of the headings above `box`: the nearest larger (or bolder) blocks whose span covers the list."""
    cand = [(b, s, t) for b, s, t in blocks if b[3] <= box[1] + 2 and s >= 1.12 * size
            and b[0] < box[2] + 200 and b[2] > box[0] - 200]
    if not cand:
        return ""
    cand.sort(key=lambda c: -c[0][3])
    near = cand[0][0]
    # (a heading and the line under it belong together: 'Coming Soon!' + 'More information … these great products!')
    return " ".join(t for b, _s, t in cand if near[1] - b[3] <= 2.5 * size or b is near)


def marked_names(text: str) -> List[str]:
    return [m.group(1).strip() for m in _MARKED.finditer(text)]


def trade_spellings(text: str) -> List[str]:
    return [m.group() for m in _TRADE.finditer(text)]


def spans(text: str, names: Set[str]) -> List[Tuple[int, int]]:
    """Where the known names stand in a text (whole words, same capitals; the longest name wins)."""
    out: List[Tuple[int, int]] = []
    for nm in sorted(names, key=len, reverse=True):
        if len(nm) < 3:
            continue
        i = text.find(nm)
        while i >= 0:
            j = i + len(nm)
            if (i == 0 or not text[i - 1].isalnum()) and (j >= len(text) or not text[j].isalnum()) \
                    and not any(a < j and i < b for a, b in out):
                out.append((i, j))
            i = text.find(nm, j)
    return sorted(out)
